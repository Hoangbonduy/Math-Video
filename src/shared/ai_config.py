"""Public generation settings; credentials never belong in these settings."""

from src.shared.paths import PROJECT_ROOT

import math
import os

from src.shared._workflow_store import WorkflowError

MODEL = "gpt-6.2-sol"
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


def get_scene_model():
    return os.environ.get('CODEX_MODEL', '').strip() or codex_settings().get('scene_model') or get_model()


def model_settings():
    config = codex_settings()
    return dict(
        model=get_model(),
        reasoning_effort=config.get('reasoning_effort', 'medium'),
        scene_model=get_scene_model(),
        scene_reasoning_effort=config.get('scene_reasoning_effort', config.get('reasoning_effort', 'medium')),
        judge_model=config.get('judge_model', 'gpt-6.3-astra'),
        judge_reasoning_effort=config.get('judge_reasoning_effort', 'medium'),
        model_override=bool(os.environ.get('CODEX_MODEL', '').strip()),
    )


def set_model_settings(value):
    import re
    from src.shared._workflow_store import atomic_write
    keys = {'model', 'reasoning_effort', 'judge_model', 'judge_reasoning_effort'}
    scene_keys = {'scene_model', 'scene_reasoning_effort'}
    if not isinstance(value, dict) or set(value) not in (keys, keys | scene_keys):
        raise WorkflowError('AI_CONFIG', 'Cấu hình phải có model và effort đầy đủ cho từng nhóm.')
    for key in ('model', 'judge_model', *(['scene_model'] if 'scene_model' in value else [])):
        if not isinstance(value[key], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,99}', value[key]):
            raise WorkflowError('AI_CONFIG', 'Tên model không hợp lệ.')
    for key in ('reasoning_effort', 'judge_reasoning_effort', *(['scene_reasoning_effort'] if 'scene_model' in value else [])):
        if value[key] not in ('low', 'medium', 'high', 'xhigh'):
            raise WorkflowError('AI_CONFIG', 'Effort không hợp lệ.')
    if os.environ.get('CODEX_MODEL', '').strip():
        raise WorkflowError('AI_CONFIG', 'CODEX_MODEL đang ghi đè model. Gỡ biến này và khởi động lại để lưu từ dashboard.')
    config = provider_settings()
    config.setdefault('codex', {}).update(value)
    atomic_write(PROJECT_ROOT / 'settings/ai_provider.json', config)
    return model_settings()


def normalize_brief(value=None, *, video_mode=None):
    from src.shared.video_mode import mode, mode_of
    if value is not None and not isinstance(value, dict):
        raise WorkflowError("INVALID_BRIEF", "Brief must be a JSON object")
    value = value or {}
    if set(value) - (set(DEFAULT_BRIEF) | {"video_mode"}):
        raise WorkflowError("INVALID_BRIEF", "Brief contains unsupported fields")
    policy = mode(video_mode) if video_mode is not None else mode_of(value)
    if "video_mode" in value and mode_of(value) != policy:
        raise WorkflowError("INVALID_BRIEF", "Brief mode does not match the project")
    defaults = dict(DEFAULT_BRIEF)
    if policy.name == "long":
        defaults.update(min_seconds=policy.minimum, max_seconds=policy.maximum, video_mode=policy.name)
    brief = dict(defaults, **value)
    for name in ("language", "audience", "requirements"):
        if not isinstance(brief[name], str) or not brief[name].strip() or len(brief[name]) > 2000:
            raise WorkflowError("INVALID_BRIEF", f"Invalid {name}")
    if brief["language"] != "vi":
        raise WorkflowError("INVALID_BRIEF", "Checkpoint 4 uses Vietnamese narration")
    for name in ("min_seconds", "max_seconds", "read_units_per_second"):
        value = brief[name]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise WorkflowError("INVALID_BRIEF", f"Invalid {name}")
    if not policy.minimum <= brief["min_seconds"] < brief["max_seconds"] <= policy.maximum:
        raise WorkflowError("INVALID_BRIEF", f"Target duration must stay within {policy.minimum}–{policy.maximum} seconds")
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
