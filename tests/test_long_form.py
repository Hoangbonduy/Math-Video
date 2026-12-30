"""Mode, workflow approval, and the first long editorial document."""

import pytest

from src.idea.long_form import import_world_model, materialize_handoff, read_world_model
from src.idea.service import inputs
from src.shared import _workflow_store as store, workflow as wf
from src.shared.paths import PROJECT_ROOT
from src.shared.review import record_review
from src.shared.video_mode import LONG, SHORT


@pytest.mark.parametrize('policy, good, bad', [
    (SHORT, [25, 29, 30, 60], [24, 61]),
    (LONG, [480, 600, 720], [479, 721]),
])
def test_read_duration_survives_approval_and_reload(tmp_path, policy, good, bad):
    for seconds in good + bad:
        root = tmp_path / str(seconds)
        wf.create_project(root, 'Kiểm thử', video_mode=policy.name)
        script = root / 'source.md'
        script.write_text('Lời dẫn', encoding='utf-8')
        wf.submit_artifact(root, 'script', 'v001', script, scene_ids=['s1'])
        with store.locked_project(root):
            project, reviews = wf._load(root)
            bundle = {}
            for name in ('script.json', 'research.json', 'generation.json'):
                component = root / name
                store.atomic_write(component, dict(script=dict(scenes=[])))
                bundle[name] = dict(path=name, sha256=store.digest(component))
            wf._latest(project, 'script', None).update(origin='ai', bundle=bundle)
            if policy == SHORT:
                project.pop('video_mode')
            wf._save(root, project, reviews)
        if seconds in bad:
            with pytest.raises(store.WorkflowError, match='READ_DURATION_OUT_OF_RANGE'):
                record_review(root, 'script', 'v001', 'approve', read_seconds=seconds)
            assert wf.get_status(root)['stage'] == 'script'
        else:
            record_review(root, 'script', 'v001', 'approve', read_seconds=seconds)
            assert wf.get_status(root)['stage'] == 'scene_design'
        assert wf.get_status(root)['video_mode'] == policy.name


def test_long_brief_rejects_portrait_and_out_of_range():
    _, brief = inputs(dict(topic='World Model'), 'long')
    assert (brief['min_seconds'], brief['max_seconds']) == (480, 720)
    for values in (dict(format='portrait'), dict(duration='479–720 giây'), dict(duration='480–721 giây')):
        with pytest.raises(store.WorkflowError):
            inputs(dict(topic='World Model', **values), 'long')


def test_world_model_import_uses_exact_narration_and_normal_review(tmp_path):
    source = PROJECT_ROOT / 'docs/world-model-long-form.md'
    script, media, research = read_world_model(source)
    narration = ' '.join(s['narration'] for s in script['scenes'])
    assert len(narration.split()) == 2683
    assert len({item['chapter'] for item in media.values()}) == 5
    assert len(research) == 6 and 'SFX' not in narration
    wf.create_project(tmp_path, 'World Model', video_mode='long')
    import_world_model(tmp_path)
    assert wf.get_status(tmp_path)['stage'] == 'script'
    record_review(tmp_path, 'script', 'v001', 'approve', read_seconds=600)
    assert wf.get_status(tmp_path)['scene_ids'] == list(media)


def test_handoff_only_returns_indices_and_metadata():
    draft = dict(title='Tên', main_idea='Ý chính', narration='Câu một. Câu hai? Câu ba.', claims=[])
    response = dict(scenes=[
        dict(end_sentence=2, chapter='Một', visual_intent='Hình 1', claim_refs=[], mode='image', queries=['robot']),
        dict(end_sentence=3, chapter='Hai', visual_intent='Hình 2', claim_refs=[], mode='animation', queries=[]),
    ])
    script, media = materialize_handoff(draft, response)
    assert ' '.join(s['narration'] for s in script['scenes']) == draft['narration']
    assert media['s1']['queries'] == ['robot']
    response['scenes'][1]['end_sentence'] = 2
    with pytest.raises(store.WorkflowError, match='INVALID_SCRIPT'):
        materialize_handoff(draft, response)
