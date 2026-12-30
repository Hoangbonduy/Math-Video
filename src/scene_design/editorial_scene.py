"""Deterministic 2D presets for the supplied World Model editorial script."""

import copy
import hashlib
import json
from pathlib import Path

from src.scene_design import media_scene
from src.shared import _workflow_store as store, workflow as wf
from src.shared._workflow_store import WorkflowError
from src.shared.job_session import _job_lock
from src.shared.paths import PROJECT_ROOT
from src.shared.task_control import checkpoint
from src.shared.video_mode import LONG

TEMPLATE = PROJECT_ROOT / 'remotion/src/EditorialScene.tsx'

# These rows are editorial inputs to the reusable diagrams, not generated TSX.
STORYBOARD = (
    ('cup', 'AI có kịp cứu chiếc cốc?', ('Một cú đẩy nhẹ', 'Nhìn mép bàn', 'Chụp cốc hay kéo khăn?'), ()),
    ('cup', 'Hai vật cản bị bỏ sót', ('Quai chắn đường kẹp', 'Nếp khăn sau đáy cốc', 'Cú chạm nào xảy ra trước?'), ()),
    ('plan', 'World Model', ('Chọn một hành động', 'Dự đoán kết quả', 'So sánh trước khi thử'), ('Cốc hiện tại', 'Tiến thẳng vào quai', 'Tiếp cận từ bên hông')),
    ('concept', 'Một câu, nhiều kết thúc', ('Đoán phần còn thiếu', 'Đổi bề mặt', 'Đổi vật liệu'), ('Cốc thủy tinh', 'Nền gạch', 'Vỡ / nảy lên')),
    ('concept', 'Mô hình ngôn ngữ học gì?', ('Đọc theo token', 'Tìm quan hệ', 'Dự đoán phần tiếp theo'), ('Vật liệu', 'Bề mặt', 'Điều có thể xảy ra')),
    ('compare', 'Hai chiếc cốc, hai quãng trượt', ('Cùng một cú đẩy', 'Ma sát khác nhau', 'Đo vị trí dừng'), ('Mặt bàn A', 'Mặt bàn B')),
    ('compare', 'Dấu vết chuyển động', ('Đánh dấu mỗi nhịp', 'So khoảng cách', 'Dự đoán điểm đón'), ('Các dấu sít lại', 'Các dấu vẫn cách xa')),
    ('plan', 'Quan sát hay can thiệp?', ('Một điểm xuất phát', 'Đứng nhìn', 'Tác động vào quai'), ('Cốc trượt', 'Nếu tiếp tục quan sát', 'Nếu chạm vào quai')),
    ('concept', 'Biểu diễn gọn', ('Nhìn toàn cảnh', 'Bỏ chi tiết thừa', 'Giữ điều quan trọng'), ('Hình ảnh quan sát', 'Các đặc điểm chính', 'Biểu diễn bằng số')),
    ('plan', 'Thử hai hành động trong máy', ('Cùng một trạng thái', 'Kẹp chạm quai', 'Kẹp từ bên hông'), ('Cốc ban đầu', 'Chạm quai → cốc xoay', 'Vòng sang bên → kẹp')),
    ('plan', 'Mục tiêu điều khiển', ('Giữ cốc đứng, xa mép', 'Chạm nhanh có thể làm đổ cốc', 'Chỉ thực hiện bước đầu'), ('Mục tiêu', 'Chạm nhanh', 'Đưa cốc xa mép bàn')),
    ('plan', 'Nhìn lại rồi tính tiếp', ('So dự đoán với camera', 'Nhận ra vị trí lệch', 'Lập kế hoạch từ vị trí mới'), ('Dự đoán', 'Camera thấy vị trí khác', 'Sửa đường đi')),
    ('ball', 'Quả bóng ra ở phía nào?', ('Bóng đang lăn', 'Bóng khuất sau tấm chắn', 'Để ngỏ nhiều khả năng'), ()),
    ('game', 'Luyện tập trong mô hình', ('Thử nhảy sớm', 'Thử tiến thêm', 'So sánh các cách đi'), ()),
    ('concept', 'Sai số trong mô hình', ('Trong mô hình: vượt hố', 'Kiểm tra thật: hụt chân', 'Cập nhật bằng trải nghiệm mới'), ('Máy đoán: vượt qua', 'Thực tế: hụt chân', 'Cập nhật dự đoán')),
    ('plan', 'V-JEPA 2 và cánh tay robot', ('Minh họa thử nghiệm', 'Dự đoán theo động tác', 'Thử với, gắp và đặt'), ('Ảnh kết quả', 'Vật đang ở ngoài khay', 'Đặt vật vào khay')),
    ('road', 'Từ bàn thí nghiệm ra đường phố', ('Độ trễ có thể quyết định kết quả', 'Một chiếc xe đi ngược chiều', 'Thử trong môi trường mô phỏng'), ()),
    ('road', 'Waymo World Model', ('Minh họa tình huống xe ngược chiều', 'Tạo tín hiệu camera và lidar', 'Đổi vị trí và đo phản ứng'), ()),
    ('concept', 'Ngôn ngữ và hành động', ('Hiểu yêu cầu', 'Chọn mục tiêu', 'Dự đoán tác động trước khi làm'), ('Cất cái cốc', 'Xác định vị trí đích', 'Lập kế hoạch')),
    ('cup', 'Trở lại chiếc cốc', ('Thử kéo khăn', 'Nếp gấp đội đáy cốc', 'Đi vòng qua quai rồi kẹp'), ()),
    ('cup', 'Bạn sẽ giao việc gì cho robot?', ('Đổi ý khi còn kịp', 'Giữ chiếc cốc đứng vững', 'Điều gì bạn muốn robot làm?'), ()),
)

PHOTOS = {
    's3': 'File:Dobot- A Robot arm.png',
    's4': 'File:Library Books Bookshelves (Unsplash).jpg',
    's13': 'File:Soccer ball on ground.jpg',
}


def _render(root, sid, duration, design, config, *, final=False):
    from src.scene_design import scene_generation as sg
    from src.scene_design.render import render_scene
    version = sg._clip_version(root, sid)
    result = render_scene(root, sid, version, TEMPLATE, 'EditorialScene',
                          dict(media_scene.profile(dict(config['render'], frame_height=9), final=final),
                               target_duration=duration), editorial_scene=design)
    if result['status'] != 'success':
        raise WorkflowError('RENDER_FAILED', result['error'])
    return result, version


def render_final(root, artifact, config):
    wf._verify(root, artifact)
    if artifact['editorial_template_sha256'] != store.digest(TEMPLATE):
        raise WorkflowError('ARTIFACT_CHANGED', 'Mẫu 2D đã thay đổi. Hãy duyệt preview mới trước khi xuất.')
    design = store.read_json(root / artifact['path'])
    return _render(root, artifact['scene_id'], design['duration'], design['props'], config, final=True)[0]


def _publish_pending(root, scene, timing, row, approval, config):
    from src.scene_design import scene_generation as sg
    sid = scene['scene_id']
    index = int(sid[1:])
    kind, heading, beats, terms = row
    props = dict(kind=kind, variant=2 if sid == 's21' else index, heading=heading, beats=list(beats), terms=list(terms))
    template_sha256 = store.digest(TEMPLATE)
    digest = hashlib.sha256(json.dumps([props, timing, template_sha256, approval, config], sort_keys=True).encode()).hexdigest()
    directory = root / 'editorial-scenes' / sid / digest
    directory.mkdir(parents=True, exist_ok=True)
    cache = directory / 'preview.json'
    if cache.exists():
        ref = store.read_json(cache)
        for field, checksum in (('path','sha256'), ('code_path','code_sha256'), ('metadata_path','metadata_sha256')):
            if store.digest(root / ref[field]) != ref[checksum]:
                raise WorkflowError('ARTIFACT_CHANGED', 'Preview 2D đã thay đổi.')
    else:
        result, version = _render(root, sid, timing['target_seconds'], props, config)
        code = str((directory / 'EditorialScene.tsx').relative_to(root))
        store.materialize(root, code, source=TEMPLATE)
        ref = sg.render_reference(root, sid, result['video_path'], dict(clip_version=version, code_path=code))
        ref['metadata_sha256'] = store.digest(root / ref['metadata_path'])
        store.atomic_write(cache, ref)
    info = ref['video']
    if (info['width'], info['height'], info['fps']) != (640, 360, 30) or abs(info['duration_seconds'] - timing['target_seconds']) > 1 / 30:
        raise WorkflowError('RENDER_FAILED', 'Preview 2D không khớp timeline hoặc kích thước đã định.')
    design = dict(scene_id=sid, narration=scene['narration'], duration=timing['target_seconds'],
                  visual_strategy=scene['visual_intent'], render_engine='remotion',
                  props=props, objects=[], groups=[], graphs=[])
    path = directory / 'design.json'
    store.materialize(root, str(path.relative_to(root)), content=(json.dumps(design, ensure_ascii=False) + '\n').encode())
    paths = [root / ref[k] for k in ('path', 'code_path', 'log_path', 'metadata_path')]
    checkpoint()
    with store.locked_project(root):
        project, reviews = wf._load(root)
        script = wf._latest(project, 'script', None)
        if project['stage'] != 'scene_design' or wf._verify_script_approval(script, wf._request(reviews, script)) != approval:
            raise WorkflowError('STALE_JOB', 'Duyệt kịch bản thay đổi khi dựng cảnh.')
        version = wf._next_version(project, 'scene_design', sid)
        wf._submit(root, project, reviews, 'scene_design', version, path, sid, None)
        artifact = wf._latest(project, 'scene_design', sid)
        artifact.update(origin='editorial_template', render_engine='remotion', remotion_render=ref,
                        editorial_template_sha256=template_sha256, bundle=sg._bundle(root, paths))
        project.setdefault('design_previews', {})[sid + ':' + version] = dict(
            ref, render_version=ref['version'], scene_id=sid, version=version, design_sha256=artifact['sha256'])
        wf._verify(root, artifact)
        wf._save(root, project, reviews)


def generate_world_model(root):
    """Render only from the approved bundled script, using local templates and current TTS."""
    from src.idea.long_form import read_world_model
    from src.preview.video_export import prepare_scene_audio
    from src.scene_design import scene_generation as sg
    from src.scene_design.design import DEFAULT_CONFIG
    root = Path(root).resolve()
    with _job_lock(root):
        with store.locked_project(root):
            project, reviews = wf._load(root)
            if project.get('video_mode') != 'long' or project['stage'] != 'scene_design':
                raise WorkflowError('WRONG_STAGE', 'Duyệt kịch bản World Model trước khi dựng offline.')
            script, payload, _ = sg._context(root, project, reviews)
            source, _, _ = read_world_model(PROJECT_ROOT / 'docs/world-model-long-form.md')
            if script.get('origin') != 'editorial_import' or payload['script']['scenes'] != source['scenes']:
                raise WorkflowError('INVALID_SCRIPT', 'Bộ mẫu offline dùng đúng kịch bản World Model từ tài liệu.')
            approval = wf._verify_script_approval(script, wf._request(reviews, script))
            if not (root / 'scene_config.json').exists():
                config = copy.deepcopy(DEFAULT_CONFIG)
                config['render'].update(resolution=[1920, 1080], fps=30, frame_height=9)
                store.atomic_write(root / 'scene_config.json', config)
            config = sg._config(root)
            directives = dict(project.get('media_directives', {}))
        scenes = payload['script']['scenes']
        timings = [prepare_scene_audio(root, scene, is_last=i == len(scenes) - 1) for i, scene in enumerate(scenes)]
        LONG.require_duration(sum(t['target_seconds'] for t in timings), 'Timeline theo giọng thật')
        for scene, timing, props in zip(scenes, timings, STORYBOARD, strict=True):
            checkpoint()
            sid = scene['scene_id']
            with store.locked_project(root):
                project, reviews = wf._load(root)
                current = wf._latest(project, 'scene_design', sid)
                if current and wf._request(reviews, current)['status'] in ('approved', 'pending'):
                    wf._verify(root, current)
                    continue
                if project['stage'] != 'scene_design':
                    break
            directive = directives.get(sid)
            if directive is None and sid in PHOTOS:
                directive = dict(mode='image', queries=[PHOTOS[sid]])
            if directive and directive.get('mode') != 'animation':
                if media_scene.try_scene(root, sid, scene, timing, directive, approval, config):
                    continue
            _publish_pending(root, scene, timing, props, approval, config)
        return wf.get_status(root)
