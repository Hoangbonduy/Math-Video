"""Local music selection and automatic narration-first mixing."""
from pathlib import Path
from src.shared import _workflow_store as store
from src.shared._workflow_store import WorkflowError

MUSIC_DIR = Path(__file__).resolve().parents[2] / 'music'
EXTENSIONS = {'.mp3', '.wav', '.m4a', '.aac', '.flac', '.ogg', '.opus'}
MIX_VERSION = 2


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
    # Normalize both sources before setting the music well below the narrator.
    # Sidechain ducking further lowers music during speech; limiter catches peaks.
    fade = min(1.5, duration / 4)
    inputs = ['-stream_loop', '-1', '-i', str(path)]
    sfx_filter = ''
    mix_inputs = '[voice][ducked]'
    mix_count = 2
    if sfx_path is not None:
        inputs.extend(['-i', str(sfx_path)])
        sfx_filter = '[2:a]aresample=48000[sfx];'
        mix_inputs = '[voice][ducked][sfx]'
        mix_count = 3
    filters = (
        '[0:a]loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000,asplit=2[voice][key];'
        '[1:a]loudnorm=I=-20:TP=-2:LRA=7,aresample=48000,volume=0.5,'
        f'afade=t=in:d={fade:.6f},afade=t=out:st={duration-fade:.6f}:d={fade:.6f}[music];'
        '[music][key]sidechaincompress=threshold=0.08:ratio=2:attack=25:release=250[ducked];'
        f'{sfx_filter}'
        f'{mix_inputs}amix=inputs={mix_count}:duration=first:normalize=0,alimiter=limit=0.95:level=false[out]'
    )
    return [*inputs, '-filter_complex', filters,
            '-map', '0:v:0', '-map', '[out]', '-t', str(duration)]
