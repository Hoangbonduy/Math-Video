"""Data handoff checks only; no visual-policy verdict before code."""
import copy
import pytest
from src.scene_design import plan_validation as gate
from src.shared._workflow_store import WorkflowError
from tests.test_scene_code_pipeline import visual_plan

def context():
    p=visual_plan()
    return dict(scene=dict(scene_id=p['scene_id'],narration=p['narration']),target_seconds=p['duration'])

def test_minimal_plan_has_no_execution_policy():
    plan=gate.prepare(visual_plan(),context())
    assert gate.validate(plan,context())==plan
    assert set(plan)==set(gate.PLAN_SCHEMA['properties'])
    assert 'conflict_reason' not in plan and 'geometry_checkpoints' not in plan

@pytest.mark.parametrize('change',[
    lambda p:p.update(duration=2),
    lambda p:p['objects'].append(copy.deepcopy(p['objects'][0])),
    lambda p:p['groups'].append(dict(id='assembly',members=['missing'])),
    lambda p:p['beats'][0].update(end=20)])
def test_broken_handoff_is_rejected(change):
    plan=visual_plan();change(plan)
    with pytest.raises(WorkflowError):gate.validate(plan,context())

def test_uncertainty_is_ordinary_plan_text():
    plan=visual_plan();plan['visual_strategy']='Uncertain cutting geometry; try a construction and inspect the rendered draft.'
    assert gate.prepare(plan,context())['visual_strategy']==plan['visual_strategy']


def two_beat_plan():
    plan=visual_plan()
    first=copy.deepcopy(plan['beats'][0])
    first.update(id='first',start=0,end=.5,narration_excerpt='Một điểm')
    second=copy.deepcopy(plan['beats'][0])
    second.update(id='second',start=.5,end=1,narration_excerpt='chuyển động.')
    plan['beats']=[first,second]
    return plan


def test_planning_milestones_do_not_require_narration_alignment():
    plan=two_beat_plan()
    # Different proposed boundaries remain valid without audio/word timestamps.
    for boundary in (.1,.55,.9):
        plan['beats'][0]['end']=boundary
        plan['beats'][1]['start']=boundary
        assert gate.validate(plan,context())==plan


@pytest.mark.parametrize('change',[
    lambda p:p['beats'][0].pop('start'),
    lambda p:p['beats'][0].update(start='0 seconds'),
    lambda p:p['beats'][0].update(start=.6,end=.8),
    lambda p:p['beats'][0].update(start=.5,end=.5),
])
def test_missing_invalid_or_backwards_milestones_still_fail(change):
    plan=two_beat_plan();change(plan)
    with pytest.raises(WorkflowError):gate.validate(plan,context())


def test_legacy_audio_sync_criterion_uses_structural_review_scope(tmp_path):
    import json
    from src.scene_design import scene_vision
    plan=two_beat_plan()
    criterion='Thông báo chỉ xuất hiện khi lời dẫn đến phần tiết lộ.'
    plan['beats'][-1]['criteria']=[criterion]
    messages=scene_vision.messages(tmp_path,plan,dict(schema_version=2),
        dict(frames=[],contact_sheets=[],sampling=dict(complete=True)),{})
    payload=json.loads(messages[1]['content'][0]['text'])
    # Existing criteria stay intact, but the reviewer receives the new scope.
    assert payload['storyboard']['beats'][-1]['criteria']==[criterion]
    assert payload['timing_review_policy']=='structural_only'
    instruction=messages[0]['content']
    assert 'Do not request audio' in instruction
    assert 'overrides timing/synchronization requirements' in instruction
    assert 'For non-timing visual requirements' in instruction
