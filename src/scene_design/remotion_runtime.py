"""Node/Remotion runtime selection, TSX policy and encoded video inspection."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from src.shared._workflow_store import WorkflowError

PROJECT=Path(__file__).resolve().parents[2]
REMOTION=PROJECT/'remotion'


def node_executable():
    configured=os.environ.get('REMOTION_NODE')
    candidates=[Path(configured).expanduser()] if configured else [Path(sys.executable).with_name('node'),Path.home()/'.conda/envs/video/bin/node']
    for path in candidates:
        if path.is_file():return str(path.resolve())
    if not configured and shutil.which('node'):return shutil.which('node')
    raise WorkflowError('DEPENDENCY_ERROR','Không tìm thấy Node.js; kích hoạt conda video hoặc đặt REMOTION_NODE.')


def python_executable():
    return sys.executable


def _run(script,stdin=None):
    env={k:v for k,v in os.environ.items() if not k.endswith('API_KEY')}
    try:
        result=subprocess.run([node_executable(),*script],cwd=REMOTION,input=stdin,capture_output=True,text=True,timeout=30,env=env)
        if result.returncode:raise ValueError(result.stderr[-2000:])
        return json.loads(result.stdout.strip().splitlines()[-1])
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        raise WorkflowError('DEPENDENCY_ERROR','Remotion chưa sẵn sàng; chạy npm ci trong remotion/. '+str(exc)) from None


def browser_executable():
    root=REMOTION/'node_modules/.remotion/chrome-headless-shell'
    for path in root.glob('*/linux64/chrome-headless-shell-linux64/chrome-headless-shell'):
        if path.is_file() and os.access(path,os.X_OK):return str(path)
    raise WorkflowError('DEPENDENCY_ERROR','Chưa có Chromium. Chạy cd remotion && npm run browser trong conda video.')


def info():
    value=_run(['-e',"const fs=require('fs');const path=require('path');const v=Number(process.versions.node.split('.')[0]);if(v<22)throw Error('Node >=22 required');const p=require('remotion/package.json');const root=path.dirname(require.resolve('remotion/package.json'));console.log(JSON.stringify({version:p.version,node_version:process.versions.node,root}));"])
    return dict(available=True,node=node_executable(),python=sys.executable,version=value['version'],node_version=value['node_version'],renderer='remotion',browser=browser_executable(),math_renderer='katex',latex_available=False)


def validate_source(source,assets=()):
    if not isinstance(source,str) or not source.strip():raise WorkflowError('INVALID_SCENE_CODE','Empty TSX source')
    value=_run([str(REMOTION/'validate.cjs')],json.dumps(dict(source=source,assets=list(assets))))
    if not value['valid']:raise WorkflowError('INVALID_SCENE_CODE','; '.join(value['errors'])[:3000])
    return source


def video_info(path):
    import av
    from fractions import Fraction
    with av.open(str(path)) as container:
        stream=container.streams.video[0]
        count=sum(1 for _ in container.decode(video=0))
        if not count:raise WorkflowError('INVALID_VIDEO','Remotion produced no frames')
        fps=float(stream.average_rate or Fraction(30))
        return dict(width=stream.width,height=stream.height,fps=fps,frame_count=count,duration_seconds=count/fps)
