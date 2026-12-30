"""Local music selection and automatic narration-first mixing."""
from pathlib import Path
from src.shared import _workflow_store as store
from src.shared._workflow_store import WorkflowError

MUSIC_DIR = Path(__file__).resolve().parents[2] / 'music'
EXTENSIONS = {'.mp3', '.wav', '.m4a', '.aac', '.flac', '.ogg', '.opus'}
MIX_VERSION = 3


def tracks():
    if not MUSIC_DIR.is_dir():
        return []
    return [dict(id=p.name, title=p.stem) for p in sorted(MUSIC_DIR.iterdir(), key=lambda p: p.name.casefold())
            if p.is_file() and not p.is_symlink() and p.suffix.lower() in EXTENSIONS]


def resolve(track_id):
    # Only direct catalog entries are accepted; never accept arbitrary paths.
    if not isinstance(track_id, str) or track_id not in {t['id'] for t in tracks()}:
        raise WorkflowError('INVALID_INPUT', 'Bài nhạc không còn trong thư mục music.')
    path = MUSIC_DIR / track_id
    if path.resolve().parent != MUSIC_DIR.resolve():
        raise WorkflowError('INVALID_INPUT', 'Đường dẫn nhạc không hợp lệ.')
    return path


def selection(track_id=None):
    if track_id is None or track_id == '':
        return None
    path = resolve(track_id)
    return dict(track_id=track_id, title=path.stem, sha256=store.digest(path), mix_version=MIX_VERSION)


def mix_arguments(path, duration, sfx_path=None):
    # Release slowly enough that the bed stays down through short scene gaps.
    fade_in = min(1.0, duration / 4)
    fade_out = min(0.9, duration / 4)
    inputs = ['-stream_loop', '-1', '-i', str(path)]
    sfx_filter = ''
    mix_inputs = '[voice][ducked]'
    mix_count = 2
    if sfx_path is not None:
        inputs.extend(['-i', str(sfx_path)])
        sfx_filter = '[2:a]aresample=48000,aformat=channel_layouts=stereo[sfx];'
        mix_inputs = '[voice][ducked][sfx]'
        mix_count = 3
    filters = (
        '[0:a]loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000,'
        'aformat=channel_layouts=stereo,asplit=2[voice][key];'
        f'[1:a]atrim=duration={duration:.6f},'
        'highpass=f=75,equalizer=f=2200:t=o:w=1.5:g=-4,'
        'loudnorm=I=-32:TP=-6:LRA=5,aresample=48000,aformat=channel_layouts=stereo,'
        f'afade=t=in:d={fade_in:.6f},afade=t=out:st={duration-fade_out:.6f}:d={fade_out:.6f}[music];'
        '[music][key]sidechaincompress=threshold=0.024:ratio=4:attack=12:release=420[ducked];'
        f'{sfx_filter}'
        f'{mix_inputs}amix=inputs={mix_count}:duration=first:normalize=0,alimiter=limit=0.95:level=false:latency=1[out]'
    )
    return [*inputs, '-filter_complex', filters,
            '-map', '0:v:0', '-map', '[out]', '-t', str(duration)]
