"""Public generation settings; credentials never belong in these settings."""

from src.shared.paths import PROJECT_ROOT

import math
import os

from src.shared._workflow_store import WorkflowError

MODEL = "gpt-6.1-terra"
BUDGET_USD = 0.50
MAX_REQUESTS = 6
MAX_OUTPUT_TOKENS = 4096
TIMEOUT_SECONDS = 180
DEFAULT_BRIEF = dict(language="vi", audience="Người xem phổ thông, không có kiến thức chuyên môn",
                     min_seconds=30, max_seconds=60, read_units_per_second=4.7,
                     requirements="Một ý chính, một ví dụ trực quan, lời dẫn tự nhiên và liền mạch")


def provider_settings():
    import json
    from pathlib import Path
    path = PROJECT_ROOT / 'settings' / 'ai_provider.json'
    try:
        value = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    except (OSError, ValueError) as exc:
        raise WorkflowError('AI_CONFIG', 'Không đọc được settings/ai_provider.json') from exc
    if not isinstance(value, dict):
        raise WorkflowError('AI_CONFIG', 'Cấu hình AI phải là object')
    return value


def get_backend():
    backend = os.environ.get('AI_BACKEND', '').strip() or provider_settings().get('backend', 'codex')
    if backend != 'codex':
        raise WorkflowError('AI_CONFIG', 'Only Codex is supported. Set AI_BACKEND=codex.')
    return 'codex'


def codex_settings():
    value = provider_settings().get('codex', {})
    if not isinstance(value, dict):
        raise WorkflowError('AI_CONFIG', 'Cấu hình Codex phải là object')
    return value


def get_model():
    get_backend()
    return os.environ.get('CODEX_MODEL', '').strip() or codex_settings().get('model') or MODEL


def normalize_brief(value=None):
    if value is not None and not isinstance(value, dict):
        raise WorkflowError("INVALID_BRIEF", "Brief must be a JSON object")
    value = value or {}
    if set(value) - set(DEFAULT_BRIEF):
        raise WorkflowError("INVALID_BRIEF", "Brief contains unsupported fields")
    brief = dict(DEFAULT_BRIEF, **value)
    for name in ("language", "audience", "requirements"):
        if not isinstance(brief[name], str) or not brief[name].strip() or len(brief[name]) > 2000:
            raise WorkflowError("INVALID_BRIEF", f"Invalid {name}")
    if brief["language"] != "vi":
        raise WorkflowError("INVALID_BRIEF", "Checkpoint 4 uses Vietnamese narration")
    for name in ("min_seconds", "max_seconds", "read_units_per_second"):
        value = brief[name]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise WorkflowError("INVALID_BRIEF", f"Invalid {name}")
    if not 25 <= brief["min_seconds"] < brief["max_seconds"] <= 60:
        raise WorkflowError("INVALID_BRIEF", "Target duration must stay within 25–60 seconds, with minimum below maximum")
    if not 0.5 <= brief["read_units_per_second"] <= 10:
        raise WorkflowError("INVALID_BRIEF", "Reading rate must stay within 0.5–10 units per second")
    return brief


def _scene_generation_flag(key, default=False):
    import json
    path = PROJECT_ROOT / 'settings' / 'scene_generation.json'
    try:
        value = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    except (OSError, ValueError) as exc:
        raise WorkflowError('AI_CONFIG', 'Không đọc được settings/scene_generation.json') from exc
    if not isinstance(value, dict) or type(value.get(key, default)) is not bool:
        raise WorkflowError('AI_CONFIG', f'{key} phải là true hoặc false')
    return value.get(key, default)


def scene_trial_enabled():
    return _scene_generation_flag('trial_mode', False)


def scene_visual_review_enabled():
    return _scene_generation_flag('visual_review', False)


def set_backend(backend):
    if backend not in ('codex',):
        raise WorkflowError('AI_CONFIG', 'Chọn Codex trong ứng dụng.')
    from pathlib import Path
    from src.shared._workflow_store import atomic_write
    config = provider_settings()
    config['backend'] = backend
    atomic_write(PROJECT_ROOT / 'settings/ai_provider.json', config)
    os.environ['AI_BACKEND'] = backend
    return dict(backend=backend, model=get_model())
