"""Resolve long-form media before any per-scene model call."""

import hashlib
import json
import os
import re
from urllib.parse import unquote, urlsplit
from datetime import date
from html import unescape

from src.scene_design import scene_assets, youtube_media
from src.shared import _workflow_store as store
from src.shared._workflow_store import WorkflowError


def verified(root, asset):
    for key, digest_key in (('path', 'sha256'), ('evidence_path', 'evidence_sha256')):
        path = store.project_path(root, asset[key])
        if not path.is_file() or store.digest(path) != asset[digest_key]:
            raise WorkflowError('ASSET_CHANGED', 'Tệp tư liệu hoặc bằng chứng quyền đã thay đổi.')
    return asset


def _tokens(text):
    return set(re.findall(r'[^\W\d_]{3,}', text.casefold())) - {
        'the', 'with', 'from', 'photo', 'image', 'file', 'jpg', 'jpeg', 'png'}


def _image(root, directory, queries):
    for query in queries:
        if not query.strip():
            continue
        folder = directory / hashlib.sha256(query.encode()).hexdigest()[:24]
        folder.mkdir(parents=True, exist_ok=True)
        try:
            candidates = scene_assets.collect(root, folder, [query], allow_deed_url=True)['assets']
            for candidate in candidates:
                verified(root, candidate)
                proof = store.read_json(root / candidate['evidence_path'])
                title = proof['raw_file_metadata'].get('title', '')
                if not _tokens(query) or not _tokens(query) <= _tokens(title):
                    continue
                author = unescape(re.sub(r'<[^>]*>', '', candidate['author'])).strip()
                source = candidate.get('source_page') or ''
                if author and source.startswith('https://commons.wikimedia.org/'):
                    return dict(candidate, kind='image', title=title.removeprefix('File:'), author=author)
        except (WorkflowError, OSError, ValueError, KeyError):
            continue
    return None


def _references(directory, queries):
    key = os.environ.get('YOUTUBE_DATA_API_KEY', '')
    if not key:
        return []
    cache = directory / 'youtube_references.json'
    stamp = date.today().isoformat()
    if cache.exists():
        saved = store.read_json(cache)
        if saved['date'] == stamp:
            return saved['items']
    items = youtube_media.search(queries[0], key) if queries else []
    store.atomic_write(cache, dict(date=stamp, items=items))
    return items


def resolve(root, directive, target_seconds):
    mode = directive.get('mode', 'animation')
    if mode == 'animation':
        return dict(asset=None, reason='Cảnh minh họa 2D')
    if mode == 'video':
        from src.scene_design import local_video
        return dict(asset=local_video.ingest(root, directive, target_seconds))
    queries = directive.get('queries', [])[:2]
    if mode in ('auto', 'image') and not directive.get('file') and directive.get('url'):
        url = urlsplit(directive['url'])
        if url.scheme == 'https' and url.netloc == 'commons.wikimedia.org' and url.path.startswith('/wiki/File:'):
            queries = [unquote(url.path.removeprefix('/wiki/')).replace('_', ' '), *queries][:2]
    directory = root / 'media-cache' / hashlib.sha256(json.dumps(
        [mode, queries], ensure_ascii=False).encode()).hexdigest()[:24]
    directory.mkdir(parents=True, exist_ok=True)
    clip_error = None
    if directive.get('file') and mode in ('image', 'auto'):
        from PIL import Image
        suffix = directive['file'].rsplit('.', 1)[-1].lower()
        if mode == 'image' or suffix in ('png', 'jpg', 'jpeg'):
            try:
                return dict(asset=_local_image(root, directive))
            except (WorkflowError, OSError, ValueError, TypeError, KeyError, Image.DecompressionBombError) as exc:
                clip_error = str(exc)
    if mode in ('auto', 'youtube'):
        if (directive.get('file') and directive['file'].lower().endswith('.mp4')) or (
                not directive.get('file') and directive.get('url')):
            try:
                return dict(asset=youtube_media.ingest(root, directive, target_seconds))
            except (WorkflowError, OSError, ValueError, TypeError, KeyError) as exc:
                clip_error = str(exc)
        references = _references(directory, queries)
    else:
        references = []
    image = _image(root, directory, queries)
    return dict(asset=image, references=references,
                reason=clip_error or (None if image else 'Không tìm thấy tư liệu phù hợp, chuyển sang 2D.'))


def _local_image(root, directive):
    """Check an original CC0/PD image and the attached grant even without Commons."""
    from PIL import Image
    from urllib.parse import urlsplit

    if directive.get('match_confirmed') is not True:
        raise WorkflowError('ASSET_MISMATCH', 'Xác nhận ảnh khớp với ý đồ cảnh.')
    original = youtube_media.inbox_file(root, directive.get('file'), {'.png', '.jpg', '.jpeg'}, 10_000_000)
    proof = youtube_media.inbox_file(root, directive.get('proof'), {'.json'}, 40_000)
    checksum = store.digest(original)
    grant = store.read_json(proof)
    source = directive.get('url', '')
    parsed = urlsplit(source)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or grant.get('source_url') != source or grant.get('sha256') != checksum
            or grant.get('license') not in ('CC0-1.0', 'Public domain')
            or grant.get('rights_confirmed') is not True
            or any(not isinstance(grant.get(k), str) or not grant[k].strip() for k in ('author', 'title', 'permission_record'))
            or len(grant['permission_record'].strip()) < 40):
        raise WorkflowError('ASSET_LICENSE_REJECTED', 'Ảnh thiếu bằng chứng CC0 hoặc Public Domain cho đúng tệp.')
    with Image.open(original) as image:
        if image.format not in ('JPEG', 'PNG') or image.width * image.height > 20_000_000:
            raise WorkflowError('ASSET_INVALID', 'Ảnh không phải PNG/JPEG hợp lệ hoặc quá lớn.')
        suffix = '.png' if image.format == 'PNG' else '.jpg'
        image.verify()
    path = 'assets/' + checksum + suffix
    evidence_checksum = store.digest(proof)
    evidence_path = 'assets/' + evidence_checksum + '.image-license.json'
    store.materialize(root, path, source=original)
    store.materialize(root, evidence_path, source=proof)
    return dict(kind='image', source_page=source, title=grant['title'], author=grant['author'],
                license=grant['license'], path=path, sha256=checksum,
                evidence_path=evidence_path, evidence_sha256=evidence_checksum)
