"""Subtle synthesized sound effects aligned with Axiora Shorts motion."""
import os
from pathlib import Path
import subprocess
import uuid

from src.shared._workflow_store import WorkflowError

SFX_VERSION = 1


def render_opening_accent(output_path, ffmpeg_tool, duration=0.16):
    """Synthesize a ~160ms -18 dB subtle opening chime/pop aligned with frame-0 HeroSpring."""
    output_path = Path(output_path)
    duration = max(0.04, float(duration))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fade_in = min(0.006, duration * 0.1)
    decay_tau = max(0.015, duration * 0.28)
    fade_out = min(0.015, duration * 0.15)
    expr = (
        f'0.165*min(1,t/{fade_in:.6f})*exp(-t/{decay_tau:.6f})*'
        '(0.74*sin(2*PI*587.33*t)+0.26*sin(2*PI*1174.66*t))'
    )
    temporary = output_path.with_name(f'.{output_path.stem}.{uuid.uuid4().hex}.wav')
    command = [
        str(ffmpeg_tool), '-hide_banner', '-loglevel', 'error', '-y',
        '-f', 'lavfi', '-i', f"aevalsrc='{expr}':s=48000:c=mono:d={duration:.6f}",
        '-af', f'afade=t=out:st={duration - fade_out:.6f}:d={fade_out:.6f}',
        '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le', str(temporary),
    ]
    try:
        process = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
        if process.returncode:
            raise WorkflowError('EXPORT_FAILED', process.stderr[-2000:] or 'Không tạo được âm nhấn mở đầu.')
        os.replace(temporary, output_path)
    finally:
        temporary.unlink(missing_ok=True)
    return output_path


def mix_arguments(sfx_path, duration):
    """Mix normalized narration with the opening accent at t=0 when no music is used."""
    filters = (
        '[0:a]loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000[voice];'
        '[1:a]aresample=48000[sfx];'
        '[voice][sfx]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=false[out]'
    )
    return ['-i', str(sfx_path), '-filter_complex', filters,
            '-map', '0:v:0', '-map', '[out]', '-t', str(duration)]
