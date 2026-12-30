"""Ingest a licensed website video supplied in the project inbox."""
import json
import math
from urllib.parse import urlsplit
from src.scene_design import youtube_media
from src.shared import _workflow_store as store
from src.shared._workflow_store import WorkflowError


def ingest(root, choice, target_seconds):
    from src.preview.video_export import _run, _tool
    source = choice.get('url', '')
    parsed = urlsplit(source)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password):
        raise WorkflowError('ASSET_URL_REJECTED', 'Cần URL trang nguồn HTTPS hợp lệ.')
    original = youtube_media.inbox_file(root, choice.get('file'), {'.mp4'}, 300_000_000)
    proof = youtube_media.inbox_file(root, choice.get('proof'), {'.json'}, 40_000)
    grant = store.read_json(proof)
    checksum = store.digest(original)
    if (grant.get('source_url') != source or grant.get('sha256') != checksum
            or not all(grant.get(k) is True for k in ('commercial', 'derivatives', 'rights_confirmed'))
            or not all(isinstance(grant.get(k), str) and grant[k].strip()
                       for k in ('author', 'title', 'license', 'permission_record', 'source_name'))
            or len(grant['permission_record'].strip()) < 40
            or len(grant['source_name']) > 80
            or '://' in grant['source_name'] or '\n' in grant['source_name']):
        raise WorkflowError('ASSET_LICENSE_REJECTED', 'Video thiếu bằng chứng quyền biên tập và dùng thương mại cho đúng tệp.')
    components = grant.get('components', [])
    if not isinstance(components, list) or len(components) > 20:
        raise WorkflowError('ASSET_LICENSE_REJECTED', 'Danh sách clip thành phần không hợp lệ.')
    for component in components:
        if (not isinstance(component, dict)
                or not all(isinstance(component.get(k), str) and component[k].strip()
                           for k in ('title', 'author', 'license', 'source_page'))
                or not component['source_page'].startswith('https://')
                or not all(type(component.get(k)) in (int, float) and math.isfinite(component[k])
                           and component[k] >= 0 for k in ('start', 'excerpt', 'timeline_offset'))
                or component['excerpt'] <= 0):
            raise WorkflowError('ASSET_LICENSE_REJECTED', 'Nguồn hoặc mốc cắt clip thành phần không hợp lệ.')
    if choice.get('match_confirmed') is not True:
        raise WorkflowError('ASSET_MISMATCH', 'Xác nhận video khớp nội dung cảnh.')
    start = choice.get('start', 0)
    if type(start) not in (int, float) or not math.isfinite(start) or not 0 <= start <= 86_400:
        raise WorkflowError('ASSET_INVALID', 'Mốc bắt đầu video không hợp lệ.')
    if not math.isfinite(target_seconds) or target_seconds <= 0:
        raise WorkflowError('ASSET_INVALID', 'Thời lượng cảnh không hợp lệ.')
    try:
        output = _run([_tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0',
            '-show_entries', 'stream=duration,codec_name,width,height', '-of', 'json', str(original)], 30)
        stream = json.loads(output)['streams'][0]
        if stream['codec_name'] != 'h264' or min(stream['width'], stream['height']) <= 0:
            raise ValueError('Cần tệp MP4 H.264.')
        seconds = float(stream['duration'])
        if not math.isfinite(seconds) or start + target_seconds > seconds + .001:
            raise ValueError('Video không đủ thời lượng cho toàn bộ cảnh; chọn đoạn dài hơn.')
        _run([_tool('ffmpeg'), '-v', 'error', '-xerror', '-ss', str(start), '-i', str(original),
            '-map', '0:v:0', '-t', str(target_seconds), '-an', '-f', 'null', '-'], 120)
    except (WorkflowError, ValueError, IndexError, KeyError) as exc:
        raise WorkflowError('ASSET_INVALID', f'Không dùng được video: {exc}') from exc
    path = 'assets/' + checksum + '.mp4'
    store.materialize(root, path, source=original)
    evidence_checksum = store.digest(proof)
    evidence_path = 'assets/' + evidence_checksum + '.permission.json'
    store.materialize(root, evidence_path, source=proof)
    return dict(kind='video', source_page=source, title=grant['title'], author=grant['author'],
        source_name=grant['source_name'], license=grant['license'], path=path, sha256=checksum,
        evidence_path=evidence_path, evidence_sha256=evidence_checksum, start=start, excerpt=target_seconds)
