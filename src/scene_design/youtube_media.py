"""Discover YouTube references and ingest originals supplied by the rights holder."""

import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, build_opener

from src.shared import _workflow_store as store
from src.shared._workflow_store import WorkflowError
from src.shared.ai_utils import NoRedirect


def video_id(url):
    parsed = urlsplit(url.strip())
    if parsed.scheme == 'https' and parsed.netloc in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
        value = parse_qs(parsed.query).get('v', [''])[0] if parsed.path == '/watch' else ''
    elif parsed.scheme == 'https' and parsed.netloc == 'youtu.be':
        value = parsed.path.removeprefix('/')
    else:
        value = ''
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', value):
        raise WorkflowError('ASSET_URL_REJECTED', 'Nhập URL video YouTube hợp lệ.')
    return value


def search(query, key):
    if not key:
        return []
    params = urlencode(dict(part='snippet', type='video', videoLicense='creativeCommon',
                            maxResults=5, q=query, key=key))
    try:
        url = 'https://www.googleapis.com/youtube/v3/search?' + params
        with build_opener(NoRedirect).open(Request(url), timeout=12) as response:
            result = json.loads(response.read(300_000))
        return [dict(url='https://www.youtube.com/watch?v=' + row['id']['videoId'],
                     title=row['snippet']['title'], author=row['snippet']['channelTitle'])
                for row in result['items']]
    except (OSError, ValueError, KeyError):
        return []


def inbox_file(root, name, suffixes, max_bytes):
    if not isinstance(name, str) or not name or Path(name).name != name or '\\' in name:
        raise WorkflowError('ASSET_INVALID', 'Chỉ nhập tên tệp đặt trong media-inbox của project.')
    path = store.project_path(root, 'media-inbox/' + name)
    if path.parent != root / 'media-inbox' or path.suffix.lower() not in suffixes:
        raise WorkflowError('ASSET_INVALID', 'Định dạng tệp tư liệu hoặc bằng chứng không hỗ trợ.')
    if not path.is_file() or not 0 < path.stat().st_size <= max_bytes:
        raise WorkflowError('ASSET_INVALID', f'Tệp {name} bị thiếu, rỗng hoặc vượt giới hạn.')
    return path


def ingest(root, choice, target_seconds):
    from src.preview.video_export import _run, _tool

    identifier = video_id(choice.get('url', ''))
    original = inbox_file(root, choice.get('file'), {'.mp4'}, 300_000_000)
    proof = inbox_file(root, choice.get('proof'), {'.json'}, 40_000)
    checksum = store.digest(original)
    grant = store.read_json(proof)
    if (grant.get('video_id') != identifier or grant.get('sha256') != checksum
            or not all(grant.get(k) is True for k in ('commercial', 'derivatives', 'original_provided', 'rights_confirmed'))
            or not all(str(grant.get(k, '')).strip() for k in ('author', 'title', 'license', 'permission_record'))
            or len(grant['permission_record'].strip()) < 40):
        raise WorkflowError('ASSET_LICENSE_REJECTED', 'Bằng chứng chưa xác nhận quyền sửa và dùng thương mại cho đúng video và tệp.')
    if choice.get('match_confirmed') is not True:
        raise WorkflowError('ASSET_MISMATCH', 'Xác nhận đoạn clip khớp với ý đồ cảnh.')
    start = choice.get('start', 0)
    if type(start) not in (int, float) or not 0 <= start <= 86_400:
        raise WorkflowError('ASSET_INVALID', 'Mốc bắt đầu clip không hợp lệ.')
    excerpt = min(target_seconds, 12)
    try:
        output = _run([_tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0',
                       '-show_entries', 'stream=duration,codec_name,width,height', '-of', 'json', str(original)], 30)
        stream = json.loads(output)['streams'][0]
        if stream['codec_name'] != 'h264' or min(stream['width'], stream['height']) <= 0:
            raise ValueError('Cần video H.264 trong tệp MP4.')
        if start + excerpt > float(stream['duration']) + 0.001:
            raise ValueError('Đoạn clip đã chọn không đủ thời lượng cho phần minh họa.')
        _run([_tool('ffmpeg'), '-v', 'error', '-xerror', '-ss', str(start), '-i', str(original),
              '-map', '0:v:0', '-t', str(excerpt), '-an', '-f', 'null', '-'], 90)
    except (WorkflowError, ValueError, IndexError, KeyError) as exc:
        raise WorkflowError('ASSET_INVALID', f'Không dùng được đoạn clip: {exc}') from exc
    path = 'assets/' + checksum + '.mp4'
    store.materialize(root, path, source=original)
    evidence_checksum = store.digest(proof)
    evidence_path = 'assets/' + evidence_checksum + '.permission.json'
    store.materialize(root, evidence_path, source=proof)
    return dict(kind='youtube', source_page='https://www.youtube.com/watch?v=' + identifier,
                title=grant['title'], author=grant['author'], license=grant['license'], path=path,
                sha256=checksum, evidence_path=evidence_path, evidence_sha256=evidence_checksum, start=start, excerpt=excerpt)
