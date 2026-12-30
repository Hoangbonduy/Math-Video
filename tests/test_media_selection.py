"""Local originals and cached image rights, without any external service."""

import io
import json

from PIL import Image
import pytest

from src.preview import video_export as ex
from src.scene_design import media_selection, scene_assets
from src.shared import _workflow_store as store


@pytest.fixture
def opened_image(monkeypatch):
    calls = []
    raw = io.BytesIO()
    Image.new('RGB', (260, 144), 'blue').save(raw, format='PNG')
    page = dict(pageid=1, title='File:Robot hand.png', imageinfo=[dict(
        mime='image/png', descriptionurl='https://commons.wikimedia.org/wiki/File:Robot_hand.png',
        url='https://upload.wikimedia.org/test.png', extmetadata={
            'LicenseShortName': {'value': 'CC0'}, 'Artist': {'value': 'Lan'},
            'LicenseUrl': {'value': 'https://creativecommons.org/publicdomain/zero/1.0/'},
        })])
    monkeypatch.setattr(scene_assets, 'search', lambda query: calls.append(query) or [page])
    monkeypatch.setattr(scene_assets, '_get', lambda *_: raw.getvalue())
    return calls


def test_open_image_is_cached_and_changed_file_falls_back(tmp_path, opened_image):
    directive = dict(mode='auto', queries=['robot hand'])
    first = media_selection.resolve(tmp_path, directive, 8)
    assert first['asset']['kind'] == 'image'
    assert media_selection.resolve(tmp_path, directive, 8) == first
    assert opened_image == ['robot hand']
    assert media_selection.resolve(tmp_path, dict(mode='image', queries=['library building']), 8)['asset'] is None
    (tmp_path / first['asset']['path']).write_bytes(b'bad image')
    assert media_selection.resolve(tmp_path, directive, 8)['asset'] is None


@pytest.fixture
def licensed_clip(tmp_path):
    inbox = tmp_path / 'media-inbox'
    inbox.mkdir()
    clip = inbox / 'clip.mp4'
    ex._run([ex._tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'color=green:s=320x180:r=30:d=3',
             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(clip)])
    proof = inbox / 'grant.json'
    proof.write_text(json.dumps(dict(video_id='abcdefghijk', sha256=store.digest(clip),
        author='Lan', title='Robot movement', license='CC BY 4.0', commercial=True, derivatives=True,
        original_provided=True, rights_confirmed=True,
        permission_record='Fixture: the creator supplied the original with permission to edit and use commercially.')))
    return dict(mode='youtube', url='https://youtu.be/abcdefghijk', file=clip.name, proof=proof.name,
                start=0.2, match_confirmed=True)


def test_clip_requires_rights_and_relevance(tmp_path, licensed_clip):
    assert media_selection.resolve(tmp_path, licensed_clip, 2)['asset']['kind'] == 'youtube'
    for edits in (dict(file=''), dict(proof=''), dict(match_confirmed=False), dict(start=3)):
        candidate = dict(licensed_clip, **edits)
        assert media_selection.resolve(tmp_path, candidate, 2)['asset'] is None
    (tmp_path / 'media-inbox/clip.mp4').write_bytes(b'broken or changed')
    assert media_selection.resolve(tmp_path, licensed_clip, 2)['asset'] is None


def test_quota_failure_falls_back_to_image(tmp_path, opened_image, monkeypatch):
    from src.scene_design import youtube_media
    monkeypatch.setenv('YOUTUBE_DATA_API_KEY', 'fixture')
    class Quota:
        def open(self, *a, **k):
            raise OSError('quota exceeded')
    monkeypatch.setattr(youtube_media, 'build_opener', lambda *_: Quota())
    result = media_selection.resolve(tmp_path, dict(mode='youtube', queries=['robot hand']), 2)
    assert result['references'] == []
    assert result['asset']['kind'] == 'image'
