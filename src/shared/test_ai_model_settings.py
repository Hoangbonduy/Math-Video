"""Model settings persistence and Codex request routing, without network calls."""
import json
import pytest
from src.shared import ai_config
from src.shared.codex_client import CodexClient
from src.shared._workflow_store import WorkflowError


@pytest.fixture
def config_root(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_config, 'PROJECT_ROOT', tmp_path)
    monkeypatch.delenv('CODEX_MODEL', raising=False)
    (tmp_path / 'settings').mkdir()
    (tmp_path / 'settings/ai_provider.json').write_text(json.dumps({
        'backend': 'codex', 'codex': {'timeout_seconds': 600}}))
    return tmp_path


def settings():
    return dict(model='gpt-6.2-sol', reasoning_effort='medium',
                judge_model='gpt-6.3-astra', judge_reasoning_effort='medium')


def test_save_reload_and_scene_payload(config_root):
    ai_config.set_model_settings(settings())
    assert ai_config.model_settings() == dict(settings(), scene_model='gpt-6.2-sol', scene_reasoning_effort='medium', model_override=False)
    saved = json.loads((config_root/'settings/ai_provider.json').read_text())
    assert saved['codex']['timeout_seconds'] == 600
    payload = CodexClient().payload([], {})
    assert (payload['model'], payload['reasoning_effort']) == ('gpt-6.2-sol', 'medium')
    changed = dict(settings(), model='gpt-6.3-astra', reasoning_effort='high',
                   judge_model='gpt-6.2-sol', judge_reasoning_effort='low')
    ai_config.set_model_settings(changed)
    assert ai_config.model_settings() == dict(changed, scene_model='gpt-6.3-astra', scene_reasoning_effort='high', model_override=False)


@pytest.mark.parametrize('changes', [dict(model='--bad'), dict(judge_model=''),
    dict(reasoning_effort='invalid'), dict(judge_reasoning_effort=None)])
def test_invalid_settings_do_not_change_file(config_root, changes):
    path = config_root/'settings/ai_provider.json'
    before = path.read_bytes()
    with pytest.raises(WorkflowError):
        ai_config.set_model_settings(dict(settings(), **changes))
    assert path.read_bytes() == before


def test_environment_override_is_visible(config_root, monkeypatch):
    monkeypatch.setenv('CODEX_MODEL', 'gpt-6.3-astra')
    assert ai_config.model_settings()['model_override']
    assert ai_config.get_model() == 'gpt-6.3-astra'
    with pytest.raises(WorkflowError):
        ai_config.set_model_settings(settings())


def test_dashboard_api_round_trip_and_busy_guard(config_root, tmp_path):
    import threading
    import urllib.request
    import urllib.error
    from src.shared.review_server import ReviewServer
    server = ReviewServer(tmp_path/'project', 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    def post(value):
        request = urllib.request.Request(server.origin+'/api/ai-models',
            data=json.dumps(dict(request_id='models-test', settings=value)).encode(),
            headers={'Content-Type':'application/json', 'Origin':server.origin,
                     'X-Review-Token':server.token})
        return urllib.request.urlopen(request)
    try:
        with post(settings()) as response:
            assert json.load(response)['judge_model'] == 'gpt-6.3-astra'
        with urllib.request.urlopen(server.origin+'/api/state') as response:
            assert json.load(response)['ai_provider']['reasoning_effort'] == 'medium'
        server.jobs['test'] = dict(state='working')
        with pytest.raises(urllib.error.HTTPError):
            post(dict(settings(), model='other-model'))
        assert ai_config.get_model() == 'gpt-6.2-sol'
    finally:
        server.shutdown()
        server.server_close()
        server.pool.shutdown(wait=True)
        thread.join()


def test_script_and_scene_models_are_independent(config_root):
    ai_config.set_model_settings(dict(settings(), scene_model='gpt-6.1-terra',
                                      scene_reasoning_effort='xhigh'))
    script = CodexClient().payload([], {})
    from src.shared.ai_client import create_scene_client
    scene = create_scene_client().payload([], {})
    from src.scene_design.scene_vision import SceneReviewClient
    vision = SceneReviewClient().payload([], {})
    assert (script['model'], script['reasoning_effort']) == ('gpt-6.2-sol', 'medium')
    for payload in (scene, vision):
        assert (payload['model'], payload['reasoning_effort']) == ('gpt-6.1-terra', 'xhigh')
    assert ai_config.get_scene_model() == 'gpt-6.1-terra'
    ai_config.set_model_settings(settings())
    assert ai_config.model_settings()['scene_reasoning_effort'] == 'xhigh'

def test_scene_plan_uses_scene_model_when_script_model_differs(config_root, tmp_path, monkeypatch):
    from src.scene_design import scene_code_pipeline
    from src.shared.ai_client import create_scene_client
    from src.shared.job_session import Session

    ai_config.set_model_settings(dict(settings(), model='gpt-6.1-terra',
                                      scene_model='gpt-6.2-sol', scene_reasoning_effort='medium'))
    client = create_scene_client()
    calls = []
    def complete(payload):
        calls.append(payload['model'])
        return dict(
            model=payload['model'],
            usage=dict(billing_source='codex_subscription'),
            choices=[dict(finish_reason='stop', message=dict(content='{"scene_id": "s1"}'))],
        )

    monkeypatch.setattr(client, 'complete', complete)
    job = dict(input=dict(model='gpt-6.2-sol'), calls=[], pricing=dict(billing_source='codex_subscription'))
    session = Session(tmp_path, job, client)
    for _ in range(2):
        assert scene_code_pipeline._ask(session, 'v3_plan_0', 'Plan a scene', {}, {}) == {'scene_id': 's1'}
    assert calls == ['gpt-6.2-sol']
    assert job['calls'][0]['model'] == 'gpt-6.2-sol'
    monkeypatch.setattr(client, 'complete', lambda payload: dict(complete(payload), model='gpt-6.1-terra'))
    with pytest.raises(WorkflowError, match='MODEL_MISMATCH'):
        scene_code_pipeline._ask(session, 'v3_plan_1', 'Plan a scene', {}, {})
