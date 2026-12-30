"""Render saved model designs in the app, without contacting a model or TTS."""
import copy,hashlib
from pathlib import Path
from types import SimpleNamespace
from src.shared import _workflow_store as store
from src.shared import workflow as wf
from src.scene_design import scene_generation as sg
from src.scene_design import scene_contract as contract
from src.scene_design import scene_render_v2
from src.scene_design import scene_drafts
from src.shared._workflow_store import WorkflowError
from src.shared.job_session import _job_lock, _now
from src.shared.ai_config import get_scene_model as get_model,get_backend


def fit_labels(design,fps=12,assets=()):
    """Bounded local label placement; preserves math, text, timing and visibility."""
    result=copy.deepcopy(design);changes=[]
    for _ in range(6):
        report=contract.motion_report(contract.compile_design(result,assets=assets),fps)
        if report['passed']:return result,changes,report
        if any(i['category']!='layout' for i in report['issues']):return result,changes,report
        ids=list(dict.fromkeys(oid for issue in report['issues'] for oid in issue['object_ids']))
        best=None;score=len(report['issues'])
        owners={b['target']:b for b in result['bindings']}
        for oid in ids:
            obj=next(o for o in result['objects'] if o['id']==oid)
            bind=owners.get(oid)
            if obj['kind']!='text' or bind and bind['kind'] not in ('label_follow','value_label'):continue
            for dx,dy in [(0,-.04),(0,.04),(-.04,0),(.04,0),(0,-.08),(0,.08),(-.08,0),(.08,0),(-.06,-.06),(.06,-.06),(-.06,.06),(.06,.06),(0,-.12),(0,.12)]:
                candidate=copy.deepcopy(result)
                if bind and bind['kind']=='label_follow':
                    target=next(b for b in candidate['bindings'] if b['id']==bind['id']);target['offset_x']+=dx;target['offset_y']+=dy
                else:
                    target=next(o for o in candidate['objects'] if o['id']==oid);target['x']+=dx;target['y']+=dy
                check=contract.motion_report(contract.compile_design(candidate,assets=assets),fps)
                if len(check['issues'])<score:
                    best=(candidate,dict(object_id=oid,dx=dx,dy=dy,reason='Separate visible text boxes and keep labels in frame'));score=len(check['issues'])
                if score==0:break
            if score==0:break
        if best is None:return result,changes,report
        result,change=best;changes.append(change)
    return result,changes,contract.motion_report(contract.compile_design(result,assets=assets),fps)


def available(root):
    root=Path(root);index=root/sg.BASE/'ledger.json'
    if not index.exists():return []
    project=store.read_json(root/'project.json');script=wf._latest(project,'script',None)
    return sorted({j['input']['scene_id'] for j in sg._jobs(root) if j['input'].get('stage')=='scene_design' and j['input'].get('script_sha256')==script['sha256'] and any((root/sg.BASE/j['job_id']).glob('round_*/design.json'))}) if script else []


def generate(project_dir,scene_id,attempt_id):
    raise WorkflowError('DESIGN_CHANGE_REQUIRED','Thiết kế Manim cũ cần được tạo lại bằng Remotion.')
