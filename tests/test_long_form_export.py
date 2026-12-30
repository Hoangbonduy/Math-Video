"""Real local Remotion and FFmpeg, including media registration and resumed export."""

import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from src.preview import video_export as ex
from src.scene_design import media_scene, scene_generation as sg
from src.scene_design.render import render_scene
from src.shared import _workflow_store as store, workflow as wf
from src.shared.review import record_review
from src.shared.video_mode import LONG, VideoMode
from tests.test_media_selection import licensed_clip, opened_image


async def fake_synthesize(text, path, rate):
    seconds = .8
    ex._run([ex._tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i',
             f'sine=frequency=440:duration={seconds}', '-c:a', 'libmp3lame', str(path)])
    words = text.split()
    span = int(seconds * 10_000_000 / len(words))
    Path(str(path) + '.words.jsonl').write_text('\n'.join(json.dumps(dict(
        type='WordBoundary', text=word, offset=index * span, duration=span))
        for index, word in enumerate(words)), encoding='utf-8')


@pytest.mark.parametrize('seconds', [479, 480, 600, 720, 721])
def test_encoded_duration_contract(seconds, monkeypatch):
    probe = dict(format=dict(duration=seconds), streams=[
        dict(codec_type='video', width=1920, height=1080, avg_frame_rate='30/1'), dict(codec_type='audio')])
    monkeypatch.setattr(ex, '_run', lambda *a, **k: json.dumps(probe))
    if LONG.accepts(seconds):
        ex._verify_long_export(Path('fixture.mp4'))
    else:
        with pytest.raises(store.WorkflowError, match='READ_DURATION_OUT_OF_RANGE'):
            ex._verify_long_export(Path('fixture.mp4'))


def setup_mixed_project(root, clip):
    wf.create_project(root, 'World Model — tích hợp', video_mode='long')
    rows = [
        dict(scene_id='s1', narration='Ảnh cánh tay.', visual_intent='Cánh tay robot.'),
        dict(scene_id='s2', narration='Đoạn phim.', visual_intent='Cánh tay chuyển động.'),
        dict(scene_id='s3', narration='Mô phỏng.', visual_intent='Hình mô phỏng có cốc.'),
    ]
    source = root / 'editorial.md'
    source.write_text('World Model', encoding='utf-8')
    wf.submit_artifact(root, 'script', 'v001', source, scene_ids=[s['scene_id'] for s in rows])
    with store.locked_project(root):
        p, r = wf._load(root)
        data = dict(script=dict(scenes=rows), brief=p['brief'], scene_media={
            's1': dict(mode='image', queries=['robot hand']), 's2': clip})
        store.atomic_write(root / 'script.json', data)
        a = wf._latest(p, 'script', None)
        a.update(origin='editorial_import', bundle={
            'script.json': dict(path='script.json', sha256=store.digest(root / 'script.json'))})
        wf._save(root, p, r)
    return rows


def test_real_mixed_export_resume_and_replace(tmp_path, opened_image, licensed_clip, monkeypatch):
    root = tmp_path / 'project'
    rows = setup_mixed_project(root, licensed_clip)
    shutil.copytree(tmp_path / 'media-inbox', root / 'media-inbox')
    # The micro-export explicitly bypasses only the 480s lower bound. The
    # independent ffprobe contract tests exercise both inclusive endpoints.
    original_require = VideoMode.require_duration
    def micro_duration(self, seconds, label):
        if label in ('Timeline theo giọng thật', 'MP4 đã mã hóa'):
            assert self == LONG and 2 < seconds < 4
        else:
            original_require(self, seconds, label)
    monkeypatch.setattr(VideoMode, 'require_duration', micro_duration)

    with patch.object(sg, 'CLIENT_FACTORY', side_effect=AssertionError('Media must not call AI')) as ai, \
         patch.object(ex, '_synthesize', side_effect=fake_synthesize):
        with pytest.raises(store.WorkflowError, match='SCRIPT_NOT_APPROVED|WRONG_STAGE'):
            # Replacement may not jump past the script gate.
            media_scene.set_directive(root, 's1', dict(mode='image', queries=['robot hand']))
        record_review(root, 'script', 'v001', 'approve', read_seconds=600)
        sg.run_scenes(root, scene_id='s1')
        sg.run_scenes(root, scene_id='s1')
        sg.run_scenes(root, scene_id='s2')
        state = wf.get_status(root)
        assert sorted(a['scene_id'] for a in state['artifacts'] if a.get('origin') == 'media_template') == ['s1', 's2']
        assert sum(r.get('approved_by') == 'media_template_technical_check' for r in state['review_history']) == 2
        assert ai.call_count == 0 and opened_image == ['robot hand']

        # A still photo must stay stable across frames, including its source label.
        image = next(a for a in state['artifacts'] if a['scene_id'] == 's1')
        frames = subprocess.check_output([ex._tool('ffmpeg'), '-v', 'error',
            '-i', str(root / image['remotion_render']['path']),
            '-vf', 'select=eq(n\\,0)+eq(n\\,15)', '-fps_mode', 'passthrough',
            '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'])
        size = 640 * 360 * 3
        assert len(frames) == size * 2
        difference = sum(abs(a - b) for a, b in zip(frames[:size], frames[size:])) / size
        assert difference < 0.5
        footer = frames[:size]
        light_pixels = sum(all(footer[(y * 640 + x) * 3 + c] > 170 for c in range(3))
                           for y in range(272, 295) for x in range(50, 120))
        assert light_pixels > 5, 'The verified author name must be visible below the photo'

        source = root / 'animation.tsx'
        source.write_text("""import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
export const GeneratedScene = () => <AbsoluteFill style={{background:'#a52027'}}>
  <div data-object-id="cup" style={{position:'absolute', top:300, left:400+useCurrentFrame(), width:180, height:220, background:'#fff'}}/>
</AbsoluteFill>;
""", encoding='utf-8')
        timing = ex.prepare_scene_audio(root, rows[2], is_last=True)
        preview = render_scene(root, 's3', 'v001', source, 'GeneratedScene',
            dict(resolution=[640, 360], fps=30, frame_height=9, target_duration=timing['target_seconds']))
        assert preview['status'] == 'success', preview
        ref = sg.render_reference(root, 's3', preview['video_path'], dict(clip_version='v001', code_path='animation.tsx'))
        design = root / 'animation.json'
        store.atomic_write(design, dict(scene_id='s3', duration=timing['target_seconds']))
        wf.submit_artifact(root, 'scene_design', 'v001', design, scene_id='s3')
        with store.locked_project(root):
            p, r = wf._load(root)
            wf._latest(p, 'scene_design', 's3')['remotion_render'] = ref
            wf._save(root, p, r)
        record_review(root, 'scene_design', 'v001', 'approve', scene_id='s3')

        from src.scene_design import scene_code_pipeline as code
        real_render = code.render_final
        stopped = False
        calls = []
        def render_final(project, artifact, config):
            nonlocal stopped
            sid = artifact['scene_id']
            calls.append(sid)
            if sid == 's2' and not stopped:
                stopped = True
                raise store.WorkflowError('TASK_PAUSED', 'Test interruption')
            if sid == 's3':
                return render_scene(root, 's3', 'v002', source, 'GeneratedScene',
                    dict(resolution=[1920, 1080], fps=30, frame_height=9, target_duration=timing['target_seconds']))
            return real_render(project, artifact, config)
        monkeypatch.setattr(code, 'render_final', render_final)
        with pytest.raises(store.WorkflowError, match='TASK_PAUSED'):
            ex.generate(root)
        result = ex.generate(root)
        assert calls == ['s1', 's2', 's2', 's3']
        assert [segment['scene_id'] for segment in result['scenes']] == ['s1', 's2', 's3']
        assert result['resolution'] == [1920, 1080]
        cues = result['captions']['cues']
        assert len(cues) >= 3 and cues[0]['start'] < cues[-1]['start']
        assert 'Lan' in (root / result['credits_path']).read_text()
        assert ex.generate(root) == result
        media_scene.set_directive(root, 's2', dict(licensed_clip, start=0.7))
        sg.run_scenes(root, scene_id='s2')
        second = ex.generate(root)
        assert calls == ['s1', 's2', 's2', 's3', 's2']
        assert second['scenes'][0]['path'] == result['scenes'][0]['path']
        assert second['scenes'][2]['path'] == result['scenes'][2]['path']
        assert second['scenes'][1]['path'] != result['scenes'][1]['path']
        assert ai.call_count == 0
