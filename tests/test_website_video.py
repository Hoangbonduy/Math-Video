"""Website clips must cover the scene and remain moving past the old 12s limit."""
import json
from pathlib import Path
import subprocess
import pytest
from src.preview import video_export as ex
from src.scene_design import local_video, media_selection, media_scene
from src.shared import _workflow_store as store
from tests.test_media_selection import licensed_clip


def website_choice(tmp_path, licensed_clip):
    proof = tmp_path / 'media-inbox/grant.json'
    grant = json.loads(proof.read_text())
    grant.update(source_url='https://example.org/robot', source_name='Example',
                 permission_record='Fixture creator permits commercial editing of this exact original video file.')
    proof.write_text(json.dumps(grant))
    return dict(licensed_clip, mode='video', url=grant['source_url'])


def test_website_clip_rights_duration_and_tamper(tmp_path, licensed_clip):
    choice = website_choice(tmp_path, licensed_clip)
    asset = media_selection.resolve(tmp_path, choice, 2)['asset']
    assert asset['kind'] == 'video' and asset['source_name'] == 'Example'
    assert asset['excerpt'] == 2
    for changes in [dict(start=2), dict(start=float('nan')), dict(match_confirmed=False),
                    dict(url='http://example.org/robot')]:
        with pytest.raises(store.WorkflowError):
            media_selection.resolve(tmp_path, dict(choice, **changes), 2)
    proof = tmp_path / 'media-inbox/grant.json'
    grant = json.loads(proof.read_text()); grant['commercial'] = False
    proof.write_text(json.dumps(grant))
    with pytest.raises(store.WorkflowError, match='ASSET_LICENSE_REJECTED'):
        media_selection.resolve(tmp_path, choice, 2)
    (tmp_path / asset['path']).write_bytes(b'changed')
    with pytest.raises(store.WorkflowError, match='ASSET_CHANGED'):
        media_selection.verified(tmp_path, asset)


def test_website_clip_keeps_video_after_twelve_seconds(tmp_path):
    inbox = tmp_path / 'media-inbox'; inbox.mkdir()
    clip = inbox / 'motion.mp4'
    ex._run([ex._tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i',
        'testsrc2=s=320x180:r=30:d=15', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(clip)])
    proof = dict(source_url='https://example.org/robot', source_name='Example',
        sha256=store.digest(clip), author='Author Name', title='Long original title hidden from video',
        license='CC0-1.0', commercial=True, derivatives=True, rights_confirmed=True,
        permission_record='Fixture creator permits commercial editing of this exact original video file.')
    store.atomic_write(inbox / 'proof.json', proof)
    choice = dict(mode='video', url=proof['source_url'], file=clip.name,
                  proof='proof.json', start=0, match_confirmed=True)
    asset = local_video.ingest(tmp_path, choice, 14)
    with pytest.raises(store.WorkflowError, match='ASSET_INVALID'):
        local_video.ingest(tmp_path, choice, 16)
    result, _ = media_scene._render(tmp_path, 's1', 14, asset,
        dict(render=dict(resolution=[1920,1080],fps=30,frame_height=9)))
    assert result['status'] == 'success'
    frames = subprocess.check_output([ex._tool('ffmpeg'), '-v', 'error', '-i', result['video_path'],
        '-vf', 'select=eq(n\\,390)+eq(n\\,405),scale=320:180', '-fps_mode', 'passthrough',
        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'])
    size = 320 * 180 * 3
    assert len(frames) == size * 2
    assert sum(abs(a-b) for a,b in zip(frames[:size], frames[size:])) / size > 1
    assert sum(max(frames[i:i+3])-min(frames[i:i+3]) > 80
               for i in range(size//2, size-3, 3)) > 500


def test_montage_credits_include_each_original(tmp_path, licensed_clip):
    import shutil
    from src.shared import workflow as wf
    root = tmp_path / 'project'
    wf.create_project(root, 'Website video', video_mode='long')
    shutil.copytree(tmp_path / 'media-inbox', root / 'media-inbox')
    choice = website_choice(root, licensed_clip)
    proof_path = root / 'media-inbox/grant.json'
    grant = json.loads(proof_path.read_text())
    grant['components'] = [dict(title='First', author='First creator', license='CC0-1.0',
        source_page='https://example.org/first', start=0, excerpt=1, timeline_offset=0),
        dict(title='Second', author='Second creator', license='CC0-1.0',
        source_page='https://example.org/second', start=3, excerpt=1, timeline_offset=1)]
    proof_path.write_text(json.dumps(grant))
    choice['start'] = 0
    asset = local_video.ingest(root, choice, 2)
    output = root / 'credits'; output.mkdir()
    result = ex._long_credits(root, output, [dict(media_asset=asset)],
        [dict(scene_id='s1', duration=2)])
    credits = (root / result['credits_path']).read_text()
    assert 'First creator' in credits and 'Second creator' in credits
    data = json.loads((root / result['sources_path']).read_text())
    assert [row['timeline_seconds'] for row in data['media']] == [0, 1]
    assert [row['source_page'] for row in data['media']] == ['https://example.org/first', 'https://example.org/second']

    trimmed = local_video.ingest(root, dict(choice, start=.5), 1)
    result = ex._long_credits(root, output, [dict(media_asset=trimmed)],
        [dict(scene_id='s1', duration=1)])
    data = json.loads((root / result['sources_path']).read_text())
    assert [row['timeline_seconds'] for row in data['media']] == [0, .5]
    assert [row['start'] for row in data['media']] == [.5, 3]
    assert [row['excerpt'] for row in data['media']] == [.5, .5]
