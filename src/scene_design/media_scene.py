"""Publish trusted Remotion media scenes through the existing review workflow."""

import hashlib
import json
from pathlib import Path

from src.scene_design import media_selection
from src.shared import _workflow_store as store, workflow as wf
from src.shared._workflow_store import WorkflowError
from src.shared.task_control import checkpoint
from src.shared.video_mode import mode_of

TEMPLATE = Path(__file__).resolve().parents[2] / 'remotion/src/MediaScene.tsx'
VIDEO_TEMPLATE = TEMPLATE.with_name('VideoScene.tsx')

def _template(asset):
    return VIDEO_TEMPLATE if asset['kind'] == 'video' else TEMPLATE


def profile(config, *, final=False):
    from src.scene_design import scene_theme
    if config['resolution'][0] > config['resolution'][1] and config.get('frame_height') == 9:
        return dict(config, resolution=[1920, 1080] if final else [640, 360], fps=30, frame_height=9)
    return scene_theme.render_profile(config, final=final)


def canvas_profile(long_form=False):
    from src.scene_design import scene_theme
    if not long_form:
        # Preserve the theme file fingerprint of previously approved scenes.
        profile = scene_theme.profile()
        profile['pacing_change_frames'] = [45, 75]
        for zone in profile['shorts_safe_zone'].values():
            height = zone['height']
            bottom = round(height * .72)
            zone.update(y_min=round(height * .10), top=round(height * .10),
                        y_max=bottom, bottom_margin=height - bottom,
                        hook_title_top_range=[round(height * .10), round(height * .14)],
                        caption_range=[round(height * .75), round(height * .82)])
        return profile
    return dict(logical_width=1600, logical_height=900, frame_width=16, frame_height=9,
                safe_bounds=[-7.2, 7.2, -3.15, 4.05], preview_resolution=[640, 360],
                final_resolution=[1920, 1080], fps=30, pacing_change_frames=[300, 450])


def _render(root, sid, duration, asset, config, *, final=False):
    from src.scene_design import scene_generation as sg
    from src.scene_design.render import render_scene
    media_selection.verified(root, asset)
    version = sg._clip_version(root, sid)
    template = _template(asset)
    render_config = dict(profile(dict(config['render'], frame_height=9), final=final),
                         target_duration=duration)
    if asset['kind'] == 'video':
        render_config['timeout_seconds'] = max(render_config.get('timeout_seconds', 300), duration * 30)
    result = render_scene(root, sid, version, template, template.stem,
                          render_config, media_asset=asset)
    if result['status'] != 'success':
        raise WorkflowError('RENDER_FAILED', result['error'])
    return result, version


def render_final(root, artifact, config):
    wf._verify(root, artifact)
    if artifact['media_template_sha256'] != store.digest(_template(artifact['media_asset'])):
        raise WorkflowError('ARTIFACT_CHANGED', 'Template tư liệu đã đổi. Dựng lại preview trước khi xuất.')
    design = store.read_json(root / artifact['path'])
    return _render(root, artifact['scene_id'], design['duration'], artifact['media_asset'], config, final=True)[0]


def set_directive(root, sid, directive):
    if not isinstance(directive, dict) or set(directive) - {
        'mode', 'queries', 'file', 'url', 'proof', 'start', 'match_confirmed'
    }:
        raise WorkflowError('INVALID_INPUT', 'Dữ liệu tư liệu không hợp lệ.')
    if directive.get('mode') not in ('auto', 'image', 'youtube', 'video', 'animation'):
        raise WorkflowError('INVALID_INPUT', 'Chế độ tư liệu không hợp lệ.')
    queries = directive.get('queries', [])
    if not isinstance(queries, list) or len(queries) > 2 or any(not isinstance(q, str) or len(q) > 160 for q in queries):
        raise WorkflowError('INVALID_INPUT', 'Nhập tối đa hai từ khóa, mỗi từ khóa tối đa 160 ký tự.')
    for name in ('file', 'url', 'proof'):
        if name in directive and (not isinstance(directive[name], str) or len(directive[name]) > 1000):
            raise WorkflowError('INVALID_INPUT', 'Tên tệp hoặc nguồn tư liệu không hợp lệ.')
    with store.locked_project(root) as root:
        project, reviews = wf._load(root)
        if mode_of(project).name != 'long' or sid not in project['scene_ids'] or project['stage'] == 'script':
            raise WorkflowError('WRONG_STAGE', 'Cần duyệt kịch bản video dài trước.')
        directives = project.setdefault('media_directives', {})
        current = wf._latest(project, 'scene_design', sid)
        previous = {k: v for k, v in directives.get(sid, {}).items() if k != 'revision'}
        if previous == directive and not current:
            return
        directives[sid] = dict(directive, revision=project['revision'])
        for artifact in project['artifacts']:
            if artifact['stage'] == 'final_video' or (artifact['scene_id'] == sid and artifact['stage'] != 'script'):
                artifact['invalidated'] = True
                review = wf._request(reviews, artifact)
                if review['status'] == 'pending':
                    review['status'] = 'superseded'
        project['stage'] = 'scene_design'
        wf._save(root, project, reviews)


def try_scene(root, sid, scene, timing, directive, approval, config):
    """Return true once a checked media template has been registered and approved."""
    from src.scene_design import scene_generation as sg

    duration = timing['target_seconds']
    inputs = dict(scene=scene, timing=timing, directive=directive, approval=approval,
                  template=store.digest(TEMPLATE), video_template=store.digest(VIDEO_TEMPLATE), config=config)
    key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    directory = root / 'media-scenes' / sid / key
    directory.mkdir(parents=True, exist_ok=True)
    selection_path = directory / 'selection.json'
    selection = store.read_json(selection_path) if selection_path.exists() else media_selection.resolve(root, directive, duration)
    if not selection_path.exists():
        store.atomic_write(selection_path, selection)
    asset = selection.get('asset')
    if not asset:
        if directive.get('mode') == 'video':
            raise WorkflowError('ASSET_INVALID', 'Cần video hợp lệ cho cảnh đã chọn chế độ video.')
        return False
    try:
        media_selection.verified(root, asset)
    except WorkflowError:
        if directive.get('mode') == 'video':
            raise
        return False
    render_path = directory / 'preview.json'
    if render_path.exists():
        ref = store.read_json(render_path)
        for field, checksum in (('path', 'sha256'), ('code_path', 'code_sha256'), ('metadata_path', 'metadata_sha256')):
            if store.digest(root / ref[field]) != ref[checksum]:
                raise WorkflowError('ARTIFACT_CHANGED', 'Preview tư liệu đã thay đổi.')
    else:
        result, version = _render(root, sid, duration, asset, config)
        code = str((directory / _template(asset).name).relative_to(root))
        store.materialize(root, code, source=_template(asset))
        ref = sg.render_reference(root, sid, result['video_path'], dict(clip_version=version, code_path=code))
        metadata = root / ref['metadata_path']
        ref['metadata_sha256'] = store.digest(metadata)
        store.atomic_write(render_path, ref)
    info = ref['video']
    if (info['width'], info['height'], info['fps']) != (640, 360, 30) or abs(info['duration_seconds'] - duration) > 1 / 30:
        raise WorkflowError('RENDER_FAILED', 'Preview tư liệu không khớp khung, tốc độ khung hình hoặc lời đọc.')
    design_path = directory / 'design.json'
    design = dict(scene_id=sid, narration=scene['narration'], duration=duration,
                  visual_strategy=scene['visual_intent'], objects=[], groups=[], graphs=[],
                  render_engine='remotion', media_asset=asset)
    store.materialize(root, str(design_path.relative_to(root)), content=(json.dumps(design, ensure_ascii=False) + '\n').encode())
    paths = [root / asset[name] for name in ('path', 'evidence_path')]
    paths += [root / ref[name] for name in ('path', 'code_path', 'log_path', 'metadata_path')]
    paths += [selection_path, render_path]
    checkpoint()
    with store.locked_project(root):
        project, reviews = wf._load(root)
        script = wf._latest(project, 'script', None)
        if (project['stage'] != 'scene_design'
                or wf._verify_script_approval(script, wf._request(reviews, script)) != approval
                or (sid in project.get('media_directives', {}) and project['media_directives'][sid] != directive)):
            raise WorkflowError('STALE_JOB', 'Kịch bản hoặc tư liệu đã thay đổi trong khi dựng cảnh.')
        version = wf._next_version(project, 'scene_design', sid)
        wf._submit(root, project, reviews, 'scene_design', version, design_path, sid, None)
        artifact = wf._latest(project, 'scene_design', sid)
        artifact.update(origin='media_template', render_engine='remotion', remotion_render=ref,
                        media_asset=asset, media_template_sha256=store.digest(_template(asset)), bundle=sg._bundle(root, paths))
        wf._verify(root, artifact)
        reference = dict(ref, render_version=ref['version'], scene_id=sid, version=version, design_sha256=artifact['sha256'])
        project.setdefault('design_previews', {})[sid + ':' + version] = reference
        wf._request(reviews, artifact).update(status='approved', decision='approve', decided_at=wf._now(),
                                             approved_by='media_template_technical_check', preview_sha256=ref['sha256'])
        if wf._all_approved(project, reviews, 'scene_design'):
            project['stage'] = wf.stages(project)[wf.stages(project).index('scene_design') + 1]
        wf._save(root, project, reviews)
    return True
