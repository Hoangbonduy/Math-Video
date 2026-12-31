"""Exercise the same named component and kit alias used by generated scenes."""
import copy
from unittest.mock import patch

import pytest

from src.scene_design import shorts
from src.shared._workflow_store import WorkflowError
from src.preview import captions


def test_shot_order():
    from src.scene_design.plan_validation import PLAN_SCHEMA
    beat = dict(id='b1', start=0, end=1, narration_excerpt='Ai?', show='listener',
                motion='turn', understand='search', criteria=['eyes turn'],
                framing='close', transition='cut', reveal='hide caller')
    plan = dict(scene_id='s1', narration='Ai?', duration=1, goal='find',
                visual_strategy='eyes', beats=[beat], objects=[dict(id='an',kind='shape')],
                groups=[], required_apis=['Camera'], recipe_ids=['group_motion'])
    context = dict(target_seconds=1)
    assert 'framing' not in shorts.unpack(plan,context,PLAN_SCHEMA)['beats'][0]
    assert context['shot_plan'][0]['end'] == 30
    beat['start'] = .3
    with pytest.raises(WorkflowError):
        shorts.unpack(plan,context,PLAN_SCHEMA)


def test_ivory_caption(tmp_path):
    p = tmp_path/'vn.ass'
    captions.write(p,[dict(scene_id='a',duration=1,audio_duration=1,
                          words=[dict(start=0,end=1,text='Đo')])],{'a':'Đo'},[1080,1920],ivory=True)
    assert '3E2410' in p.read_text() and '6B7900' in p.read_text()


def test_real_short(tmp_path):
    source = shorts.MARKER + """import React from 'react';
import {useCurrentFrame} from 'remotion';
import {Camera,Street,Character,Shot,reaction,Measure,HookTitle} from './kit';
export const GeneratedScene=()=>{
 const f=useCurrentFrame(), pose=reaction(f,4);
 return <><HookTitle>Ai vừa gọi?</HookTitle>
 <Shot start={0} end={32}>
 <Camera x={f*2} zoom={1+f/110} back={<Street/>} front={<Street near/>}>
 <Character id="an" x={420} y={1080} scale={1.65} hat="#233B64" scarf="#B73D45"
 coat="#FAF8EA" {...pose} talk={f<4} arms={[0,-pose.lift*50]} elbows={[0,-pose.lift*60]}
 mood={f>6?'surprise':'joy'} />
 </Camera></Shot>
 <Shot start={32} end={50}><Camera locked><Measure id="width" x={300} y={800} width={224}/></Camera></Shot></>;
};"""
    from tests.test_scene_code_pipeline import CodeRouter, visual_plan
    from src.scene_design import scene_code_pipeline as pipeline, scene_generation as sg
    from src.shared.job_session import Session
    from src.shared import _workflow_store as store

    plan = visual_plan()
    plan['required_apis'] = ['Character','Camera','Street','Shot','Measure']
    router = CodeRouter([source.removeprefix(shorts.MARKER)],plan=plan)
    directory = tmp_path/'generation'/'direct'
    directory.mkdir(parents=True)
    job = dict(job_id='direct',input=dict(stage='scene_design',max_repairs=0),
               calls=[],status='working',pricing=router.preflight())
    session = Session(directory,job,router,None,budget_usd=.5,other_used=0)
    context = dict(scene=dict(scene_id='s1',narration=plan['narration']),
                   target_seconds=50/30,config=copy.deepcopy(sg.DEFAULT_CONFIG),script={},brief={},
                   visual_profile=shorts.PROFILE,character_registry=shorts.CAST,visual_review=False)
    path,meta = pipeline.generate(tmp_path,directory,session,context)
    design = store.read_json(path)
    assert design['shot_plan'][0]['end']==50
    ref = meta['remotion_render']
    assert ref['shorts_library']==shorts.library_hash()
    assert ref['shorts_style']==shorts.STYLE
    assert meta['quality_passed'],store.read_json(tmp_path/meta['quality_path'])['issues']
    with patch.object(shorts,'library_hash',return_value='changed'):
        with pytest.raises(WorkflowError,match='ARTIFACT_CHANGED'):
            pipeline.render_final(tmp_path,dict(meta,path=str(path.relative_to(tmp_path)),
                                                sha256=store.digest(path)))
    import av
    with av.open(str(tmp_path/ref['path'])) as movie:
        frames=[f.to_image() for f in movie.decode(video=0)]
    assert len(frames)==50
    for frame in frames:
        assert max(abs(a-b) for a,b in zip(frame.getpixel((8,8)),(248,247,242))) < 9
    assert frames[0].crop((100,220,220,350)).tobytes()!=frames[24].crop((100,220,220,350)).tobytes()


def test_code_only_and_stable_roles():
    for source in ('<img src="a"/>','<image href="b"/>','staticFile("c")','url(https://example.org/a)'):
        with pytest.raises(WorkflowError):
            shorts.validate_art(source)
    shorts.validate_art('<svg><path fill="url(#shadow)" /></svg>')
    cast=shorts.character_registry('one')
    assert cast == shorts.character_registry('one')
    cast['lead']['coat']='changed'
    assert shorts.character_registry('one')['lead']['coat']!='changed'


def test_new_and_existing_project(tmp_path):
    from src.shared import workflow, _workflow_store as store
    from src.idea import service
    from src.scene_design.media_scene import canvas_profile
    for kind in ('short','long'):
        root=tmp_path/kind
        workflow.create_project(root,'Test',video_mode=kind)
        project,reviews=store.load(root)
        assert (project.get('shorts_style')==shorts.STYLE)==(kind=='short')
        if kind=='short':
            project.pop('shorts_style')
            workflow._save(root,project,reviews)
            workflow.get_status(root)
            assert 'shorts_style' not in store.load(root)[0]
            service.apply_idea(root,dict(topic='Test'),force_new=True)
            project,_=store.load(root)
            assert project['shorts_style']==shorts.STYLE
            assert project['idea']['format']=='portrait'
    assert canvas_profile(False)['pacing_change_frames']==shorts.PROFILE['pacing']
    assert canvas_profile(True)['pacing_change_frames']==[300,450]


def test_pause_preserves_word_positions():
    from src.preview import video_export as ex
    with patch.object(ex,'_silence_intervals',return_value=[(.5,1.5)]):
        ranges=ex._speech_ranges('',2,pause_keep=.45)
        assert sum(b-a for a,b in ranges)==pytest.approx(1.45)
        mapped=ex._map_words([dict(text='Vì',offset=15000000,duration=3000000)],ranges)
        assert mapped[0]['start']==pytest.approx(.95)
