"""Regression checks for reusable assets and frame-level constraints."""
import json
import subprocess

import pytest

from src.scene_design import registry as reg


def test_motion_audit():
    clip=dict(cameraX=450,cameraY=800,zoom=1,cut=False,
              tracks=[dict(id='an',keys=[dict(at=0,x=1),dict(at=1,x=2)])])
    rows=[dict(frame=i,issues=[],feet=dict(an=[i,0])) for i in range(4)]
    assert not reg.audit(clip,reg.boundary(clip,0),rows[::-1],4)
    assert reg.audit(clip,reg.boundary(clip,-1),rows,4)
    clip['cut']=True
    assert not reg.audit(clip,reg.boundary(clip,-1),rows,4)
    rows.append(dict(frame=4,issues=[],feet=dict(an=[4,0])))
    assert 'trượt' in reg.audit(clip,None,rows,5)[0]['problem']
    assert reg.audit(clip,None,rows[:2]*2,4)
    rows[0]['issues']=[['an','Không chạm công tắc']]
    assert reg.audit(clip,None,rows,5)[0]['time']==0


def test_old_video_does_not_skip_cast_rebuild(tmp_path,monkeypatch):
    from src.scene_design import scene_generation as sg
    from src.shared import workflow
    cast=dict(approved=True,assets=[dict(id='an',scenes=['s1','s2'])])
    monkeypatch.setattr(reg,'get',lambda *_:cast)
    ref=dict(path='old.mp4')
    (tmp_path/'old.mp4').write_bytes(b'video')
    monkeypatch.setattr(workflow,'_latest',lambda *_:dict(remotion_render=ref))
    project=dict(shorts_style=reg.STYLE)
    assert sg._has_scene_video(tmp_path,{},'s1',{})
    assert not sg._has_scene_video(tmp_path,project,'s1',{})
    ref['cast_hash']=reg.fingerprint(cast['assets'])
    assert sg._has_scene_video(tmp_path,project,'s1',{})
    cast['assets'][0]['color']='#123456'
    assert not sg._has_scene_video(tmp_path,project,'s1',{'s1':dict(reference=ref)})


def test_track_binding():
    key=dict(at=0,gaze=0,head=0,height=0,target='')
    ctx=dict(cast=[dict(id='an')])
    clip=dict(cameraX=450,cameraY=800,zoom=1,cut=False,
              tracks=[dict(id='an',keys=[key,dict(key,at=1)])])
    assert json.loads(reg.pack(ctx,clip).split(' ',2)[2])['assets']==ctx['cast']
    for invalid in (dict(clip,tracks=[]),dict(clip,zoom=10),
                    dict(clip,tracks=[dict(id='an',keys=[key,key])])):
        with pytest.raises(reg.WorkflowError):
            reg.pack(ctx,invalid)


def test_two_link_lengths():
    subprocess.run(['node','--input-type=module','-e',"""
import {solve,pose} from './motion.mjs';
import assert from 'node:assert/strict';
for(const side of [-1,1])for(const target of [[0,0],[100,10],[300,400]]){
 const [mid,end]=solve([0,0],target,72,side);
 assert(Math.abs(Math.hypot(...mid)-72)<1e-6);
 assert(Math.abs(Math.hypot(mid[0]-end[0],mid[1]-end[1])-72)<1e-6);
 assert(Math.abs(Math.hypot(...end)-Math.min(144,Math.hypot(...target)))<1e-6);
}
const fade=pose([{at:0,handX:630,handY:500},{at:1,handX:0,handY:0}],.5);
assert.equal(fade.handX,630);
assert.equal(fade.handWeight,.5);
assert.equal(pose([{at:0,y:100,action:'jump',height:50},{at:1,y:100}],.5).y,50);
"""],cwd=reg.ENGINE,check=True)
