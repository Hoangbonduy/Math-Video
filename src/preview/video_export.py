"""Export approved Remotion scenes with mode-specific narration."""
import asyncio
import hashlib
import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

from src.shared import _workflow_store as store, workflow as wf
from src.shared._workflow_store import WorkflowError
from src.shared.job_session import _job_lock
from src.shared.video_mode import LONG, SHORT, mode_of
from src.shared.task_control import checkpoint, watch_process

VOICE = 'vi-VN-NamMinhNeural'
SHORT_VOICE = 'vieneu-v3-turbo-default-v1'
SHORT_VOICE_LABEL = 'VieNeu-TTS · Hải Đăng'
EDGE_VOICE_LABEL = 'Microsoft Edge TTS · NamMinh'
RATES = ('-10%', '+0%', '+10%', '+15%', '+20%', '+25%')
DEFAULT_RATE = '+15%'
VERSION = 6
SEGMENT_VERSION = 4
AUDIO_VERSION = 4
SCENE_GAP = .18
# Trim boundaries and cap long pauses, retaining a natural short breath.
SILENCE_FILTER = 'silencedetect=noise=-40dB:d=0.02'
PAUSE_THRESHOLD = .30
PAUSE_KEEP = .22
TRAILING_TAIL = .015
MAX_TRAILING_SILENCE = .25
MIN_FINAL_FRAME_LUMA = 8.0



def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _rate(rate):
    if rate not in RATES:
        raise WorkflowError('INVALID_INPUT', 'Tốc độ giọng đọc không hợp lệ.')
    return rate


def _tool(name):
    sibling = Path(sys.executable).parent / name
    result = str(sibling) if sibling.is_file() else shutil.which(name)
    if not result:
        raise WorkflowError('DEPENDENCY_ERROR', f'Conda video thiếu {name}.')
    return result


def _run(command, timeout=900, include_stderr=False, *, input_text=None):
    checkpoint()
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        stdin=subprocess.PIPE if input_text is not None else None, text=True, encoding='utf-8',
        errors='replace', start_new_session=True)
    with watch_process(process):
        try:
            out, err = process.communicate(input=input_text, timeout=timeout)
        except subprocess.TimeoutExpired:
            import signal
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise WorkflowError('EXPORT_TIMEOUT', 'Xuất video quá thời gian chờ.') from None
    checkpoint()
    if process.returncode:
        raise WorkflowError('EXPORT_FAILED', err[-2000:])
    return out + err if include_stderr else out


def _duration(path):
    value = json.loads(_run([_tool('ffprobe'), '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', str(path)], 30))
    duration = float(value['format']['duration'])
    if not 0 < duration < 3600:
        raise WorkflowError('EXPORT_FAILED', 'Thời lượng media không hợp lệ.')
    return duration


def _resolution(path):
    value = json.loads(_run([_tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height', '-of', 'json', str(path)], 30))
    stream = value['streams'][0]
    return [stream['width'], stream['height']]


def _selection(project, reviews):
    script = wf._latest(project, 'script', None)
    scenes, missing = [], []
    if not script or wf._request(reviews, script)['status'] != 'approved':
        return None, [], ['Kịch bản chưa được duyệt.']
    for sid in project['scene_ids']:
        design = wf._latest(project, 'scene_design', sid)
        if (not design or wf._request(reviews, design)['status'] != 'approved'
                or not design.get('remotion_render')):
            missing.append(sid)
        else:
            scenes.append(design)
    return script, scenes, missing


def _snapshot(root):
    with store.locked_project(root) as locked:
        project, reviews = wf._load(locked)
        script, designs, missing = _selection(project, reviews)
        if missing:
            raise WorkflowError('EXPORT_NOT_READY', 'Cần duyệt đủ thiết kế trước khi xuất: ' + ', '.join(missing))
        wf._verify(locked, script)
        if wf.requires_read_check(script):
            wf._verify_script_approval(script, wf._request(reviews, script))
        payload = store.read_json(store.project_path(locked, script['bundle']['script.json']['path']))
        narration = {s['scene_id']: s['narration'] for s in payload['script']['scenes']}
        config = store.read_json(locked / 'scene_config.json')
        if wf.requires_read_check(script):
            config['_validate_video_duration'] = True
        for design in designs:
            wf._verify(locked, design)
        selection = dict(script_sha256=script['sha256'], scenes=[dict(scene_id=a['scene_id'],
            sha256=a['sha256'], video_sha256=a['remotion_render']['sha256']) for a in designs])
        if mode_of(project) == LONG:
            selection['video_mode'] = 'long'
        return selection, designs, narration, config


def status(root):
    from src.preview.music import tracks
    root = Path(root)
    with store.locked_project(root) as locked:
        project, reviews = store.load(locked)
        script, designs, missing = _selection(project, reviews)
    from src.scene_design.scene_theme import FINAL_RESOLUTION
    long_form = mode_of(project) == LONG
    voice = VOICE if long_form else SHORT_VOICE
    result = dict(target_resolution=[1920, 1080] if long_form else list(FINAL_RESOLUTION), voice=voice,
                  voice_label=EDGE_VOICE_LABEL if long_form else SHORT_VOICE_LABEL,
                  ready=bool(script) and not missing and bool(designs), missing=missing, scene_count=len(project['scene_ids']),
                  rates=list(RATES), default_rate=DEFAULT_RATE)
    path = root / 'exports' / 'state.json'
    saved = store.read_json(path) if path.exists() else {}
    result.update(saved)
    # A previous MP4 remains downloadable, but is labelled stale after design edits.
    current = dict(script_sha256=script['sha256'] if script else None, scenes=[dict(scene_id=a['scene_id'],
        sha256=a['sha256'], video_sha256=a['remotion_render']['sha256']) for a in designs])
    if mode_of(project) == LONG:
        current['video_mode'] = 'long'
    result['stale'] = bool(saved.get('selection') and (saved['selection'] != current
        or saved.get('pipeline_version') != VERSION or saved.get('voice') != voice))
    sample = root / 'exports' / 'sample.json'
    if sample.exists():
        sample_info = store.read_json(sample)
        if sample_info.get('voice') == voice:
            result['sample'] = sample_info
    from src.preview.music import MIX_VERSION
    if saved.get('music') and saved['music'].get('mix_version') != MIX_VERSION:
        result['stale'] = True
    if isinstance(result.get('no_music'), dict):
        result['no_music'] = dict(result['no_music'])
        result['no_music']['stale'] = bool(
            result['no_music'].get('selection') != current
            or result['no_music'].get('pipeline_version') != VERSION
            or result['no_music'].get('voice') != voice
        )
    result['music_tracks'] = tracks()
    return result


def media_files(root):
    root = Path(root)
    result = set()
    for record in ('state.json', 'sample.json'):
        path = root / 'exports' / record
        if not path.exists():
            continue
        data = store.read_json(path)
        for key in ('path', 'manifest_path', 'audio_path', 'credits_path', 'sources_path'):
            if data.get(key):
                result.add(store.project_path(root, data[key]).resolve())
        if isinstance(data.get('no_music'), dict):
            for key in ('path', 'manifest_path', 'credits_path', 'sources_path'):
                if data['no_music'].get(key):
                    result.add(store.project_path(root, data['no_music'][key]).resolve())
    return result


async def _synthesize(text, path, rate):
    import edge_tts
    import aiohttp
    import unicodedata
    text = unicodedata.normalize('NFC', ' '.join(text.split()))
    # Edge occasionally completes a connection without returning audio. A fresh
    # Communicate instance is required for each retry; never cache partial MP3s.
    for attempt in range(3):
        checkpoint()
        try:
            await asyncio.wait_for(
                edge_tts.Communicate(
                    text, VOICE, rate=rate, boundary='WordBoundary',
                    max_retries=6, retry_delay=0.5,
                ).save(str(path), str(path) + '.words.jsonl'),
                timeout=90,
            )
            return
        except (edge_tts.exceptions.EdgeTTSException, aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
            Path(path).unlink(missing_ok=True)
            Path(str(path) + '.words.jsonl').unlink(missing_ok=True)
            if attempt == 2:
                raise WorkflowError('EDGE_TTS_FAILED', 'Edge TTS chưa trả được tiếng NamMinh sau 3 lần thử. Đoạn tiếng đã tạo vẫn được giữ; bấm xuất lại để tiếp tục. ' + str(exc)[:200]) from exc
            await asyncio.sleep(5 + attempt * 10)



def _join_sentence_audio(root, text, rate, output, require_words):
    # Short requests can succeed when Edge repeatedly closes a long request.
    # Each part uses the normal verified cache, so another retry keeps completed parts.
    parts = [part.strip() for part in re.split(r'(?<=[.!?;:,])\s+', text) if part.strip()]
    if len(parts) < 2:
        return False
    import tempfile
    words, offset = [], 0
    with tempfile.TemporaryDirectory(prefix='tts-parts-', dir=output.parent) as folder:
        directory = Path(folder)
        files = []
        for index, part in enumerate(parts):
            checkpoint()
            audio, _ = _raw_audio(root, part, rate, require_words=require_words)
            metadata = store.read_json(audio.with_suffix('.json'))
            decoded = directory / f'part_{index}.wav'
            _run([_tool('ffmpeg'), '-v', 'error', '-y', '-i', str(audio),
                  '-ar', '24000', '-ac', '1', '-c:a', 'pcm_s16le', str(decoded)])
            duration = _duration(decoded)
            for item in metadata.get('words', []):
                words.append(dict(item, offset=item['offset'] + offset))
            offset += round(duration * 10_000_000)
            files.append(decoded)
        concat = directory / 'concat.txt'
        concat.write_text(''.join("file '" + p.name + "'\n" for p in files))
        _run([_tool('ffmpeg'), '-v', 'error', '-y', '-f', 'concat', '-safe', '1',
              '-i', str(concat), '-c:a', 'libmp3lame', '-b:a', '128k', str(output)])
        Path(str(output) + '.words.jsonl').write_text(
            '\n'.join(json.dumps(w, ensure_ascii=False) for w in words), encoding='utf-8')
    return True


def _raw_audio(root, text, rate, require_words=False):
    identity = dict(voice=VOICE, rate=rate, text=text)
    if require_words:
        identity['boundary'] = 'WordBoundary-v1'
    key = _hash(identity)
    path = root / 'exports' / 'audio' / (key + '.mp3')
    meta = path.with_suffix('.json')
    if path.exists() and meta.exists():
        cached = store.read_json(meta)
        if store.digest(path) != cached['sha256']:
            raise WorkflowError('ARTIFACT_CHANGED', 'File giọng đọc đã thay đổi.')
        return path, cached['duration']
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(key + '.' + uuid.uuid4().hex + '.mp3')
    try:
        checkpoint()
        try:
            asyncio.run(_synthesize(text, temporary, rate))
        except WorkflowError as exc:
            if exc.code != 'EDGE_TTS_FAILED' or not _join_sentence_audio(root, text, rate, temporary, require_words):
                raise
        checkpoint()
        duration = _duration(temporary)
        os.replace(temporary, path)
        word_path = Path(str(temporary) + '.words.jsonl')
        words = [json.loads(line) for line in word_path.read_text().splitlines() if line.strip()] if word_path.exists() else []
        if require_words and not words:
            raise WorkflowError('EXPORT_FAILED', 'Giọng đọc chưa trả mốc thời gian từng từ. Hãy xuất lại.')
        store.atomic_write(meta, dict(voice=VOICE, rate=rate, text=text, duration=duration, words=words, sha256=store.digest(path)))
    finally:
        temporary.unlink(missing_ok=True)
        Path(str(temporary) + '.words.jsonl').unlink(missing_ok=True)
    return path, duration



def _vieneu_audio(root, text, rate):
    import fcntl

    key = _hash(dict(voice=SHORT_VOICE, rate=rate, text=text))
    path = root / 'exports' / 'audio' / (key + '.wav')
    meta = path.with_suffix('.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        checkpoint()
        if path.exists() and meta.exists():
            cached = store.read_json(meta)
            if store.digest(path) != cached['sha256']:
                raise WorkflowError('ARTIFACT_CHANGED', 'File giọng đọc đã thay đổi.')
            return path, cached['duration']
        sdk = Path(os.environ.get('VIENEU_TTS_DIR', Path.home() / 'experiments' / 'VieNeu-TTS'))
        python = sdk / '.venv' / 'bin' / 'python'
        if not python.is_file():
            raise WorkflowError('DEPENDENCY_ERROR', f'Không tìm thấy Python của VieNeu-TTS tại {python}.')
        temporary = path.with_name(key + '.' + uuid.uuid4().hex + '.wav')
        words_path = temporary.with_suffix('.json')
        native = temporary.with_suffix('.native.wav')
        try:
            try:
                _run([str(python), str(Path(__file__).with_name('vieneu_worker.py').resolve()),
                      str(temporary), str(native), _tool('ffmpeg'), str(1 + int(rate[:-1]) / 100)],
                     input_text=json.dumps(text))
            except WorkflowError as exc:
                if exc.code not in ('EXPORT_FAILED', 'EXPORT_TIMEOUT'):
                    raise
                raise WorkflowError('VIENEU_TTS_FAILED', f'Không tạo được lời đọc VieNeu-TTS. {exc}') from exc
            duration = _duration(temporary)
            words = store.read_json(words_path)
            os.replace(temporary, path)
            store.atomic_write(meta, dict(voice=SHORT_VOICE, rate=rate, text=text, duration=duration,
                words=words, sha256=store.digest(path)))
        finally:
            temporary.unlink(missing_ok=True)
            native.unlink(missing_ok=True)
            words_path.unlink(missing_ok=True)
    return path, duration


def _silence_intervals(log, duration):
    silences = []
    start = None
    for match in re.finditer(r'silence_(start|end):\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)', log):
        kind, value = match.group(1), float(match.group(2))
        if kind == 'start':
            start = value
        elif start is not None:
            silences.append((max(0., start), min(duration, value)))
            start = None
    if start is not None:
        silences.append((max(0., start), duration))
    return silences


def _speech_ranges(log, duration, *, pause_keep=PAUSE_KEEP):
    """Retain speech and short pauses; remove boundaries and shorten long gaps."""
    silences = _silence_intervals(log, duration)
    cursor, ranges = 0., []
    for start, end in silences:
        if start <= .025:
            cursor = end
        elif end >= duration - .025:
            # Keep a 15ms safety tail so final Vietnamese consonants are not clipped.
            tail_end = min(end, start + TRAILING_TAIL)
            if tail_end > cursor:
                ranges.append((cursor, tail_end))
            cursor = duration
        elif end - start >= max(PAUSE_THRESHOLD, pause_keep):
            cut_start, cut_end = start + pause_keep / 2, end - pause_keep / 2
            if cut_start > cursor:
                ranges.append((cursor, cut_start))
            cursor = cut_end
    if cursor < duration:
        ranges.append((cursor, duration))
    return [(start, end) for start, end in ranges if end - start > .001]



def _map_words(words, ranges):
    # Map word offsets through the same cuts used to produce the WAV.
    def mapped(value):
        return sum(max(0., min(end, value) - start) for start, end in ranges)
    result = []
    for word in words:
        start = mapped(word['offset'] / 10_000_000)
        end = mapped((word['offset'] + word['duration']) / 10_000_000)
        if end > start:
            result.append(dict(text=word['text'], start=start, end=end))
    return result


def _audio(root, text, rate, require_words=False, *, voice=VOICE, ivory=False):
    """Cache processed PCM separately from the provider audio."""
    root = Path(root); _rate(rate)
    if voice == SHORT_VOICE:
        raw, raw_duration = _vieneu_audio(root, text, rate)
    else:
        raw, raw_duration = _raw_audio(root, text, rate, require_words=require_words)
    # Preserve short rhetorical pauses after the synthesizer has interpreted punctuation.
    pause_keep = .45 if ivory and voice == SHORT_VOICE and re.search(r'[?…:!]|[.]\s', text) else PAUSE_KEEP
    key = _hash(dict(raw_sha256=store.digest(raw), version=AUDIO_VERSION, filter=SILENCE_FILTER,
                     pause_threshold=PAUSE_THRESHOLD, pause_keep=pause_keep, trailing_tail=TRAILING_TAIL))
    path = root / 'exports' / 'audio' / (key + '.wav')
    meta = path.with_suffix('.json')
    if path.exists() and meta.exists():
        cached = store.read_json(meta)
        if store.digest(path) != cached['sha256']:
            raise WorkflowError('ARTIFACT_CHANGED', 'File giọng đọc đã thay đổi.')
        if not require_words or cached.get('words'):
            return path, cached['duration']
    temporary = path.with_name(key + '.' + uuid.uuid4().hex + '.wav')
    decoded = temporary.with_suffix('.source.wav')
    try:
        # Detect on decoded PCM so MP3 encoder delay/padding cannot skew edges.
        log = _run([_tool('ffmpeg'), '-hide_banner', '-nostats', '-y', '-i', str(raw),
            '-af', SILENCE_FILTER, '-c:a', 'pcm_s16le', str(decoded)], include_stderr=True)
        ranges = _speech_ranges(log, _duration(decoded), pause_keep=pause_keep)
        if not ranges:
            raise WorkflowError('EXPORT_FAILED', 'Giọng đọc chỉ có khoảng lặng.')
        filters = [f'[0:a]atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS[a{i}]'
                   for i, (start, end) in enumerate(ranges)]
        filters.append(''.join(f'[a{i}]' for i in range(len(ranges))) +
                       f'concat=n={len(ranges)}:v=0:a=1[out]')
        _run([_tool('ffmpeg'), '-v', 'error', '-y', '-i', str(decoded),
              '-filter_complex', ';'.join(filters), '-map', '[out]',
              '-c:a', 'pcm_s16le', str(temporary)])
        duration = _duration(temporary)
        os.replace(temporary, path)
        store.atomic_write(meta, dict(version=AUDIO_VERSION, voice=voice, rate=rate,
            duration=duration, raw_duration=raw_duration, raw_path=str(raw.relative_to(root)),
            sha256=store.digest(path), words=_map_words(store.read_json(raw.with_suffix('.json')).get('words', []), ranges)))
    finally:
        temporary.unlink(missing_ok=True)
        decoded.unlink(missing_ok=True)
    return path, duration


def _scene_duration(audio_duration, gap=SCENE_GAP, fps=30):
    return math.ceil((audio_duration + gap) * fps) / fps


def prepare_scene_audio(root, scene, fps=30, *, is_last=False):
    """Called before planning a new scene; fail rather than guess TTS duration."""
    root = Path(root)
    project, _ = store.load(root)
    voice = VOICE if mode_of(project) == LONG else SHORT_VOICE
    options = {'ivory': True} if project.get('shorts_style') else {}
    audio, duration = _audio(root, scene['narration'], DEFAULT_RATE, voice=voice, **options)
    cues = {}
    if voice == SHORT_VOICE and project.get('shorts_style'):
        words = store.read_json(audio.with_suffix('.json')).get('words', [])
        cues['word_cues'] = [[w['text'],round(w['start'],3),round(w['end'],3)] for w in words]
    return dict(**cues, audio_path=str(audio.relative_to(root)), sha256=store.digest(audio),
        voice=voice, rate=DEFAULT_RATE, audio_version=AUDIO_VERSION,
        audio_duration=duration, scene_gap=0 if is_last else SCENE_GAP,
        target_seconds=_scene_duration(duration, gap=0 if is_last else SCENE_GAP, fps=fps))


def sample(root, rate=DEFAULT_RATE):
    root = Path(root); _rate(rate)
    with _job_lock(root):
        project, _ = store.load(root)
        voice = VOICE if mode_of(project) == LONG else SHORT_VOICE
        speaker = 'Nam Minh' if voice == VOICE else 'Hải Đăng'
        audio, duration = _audio(root, f'Xin chào, đây là giọng {speaker}. Cùng khám phá những ý tưởng thú vị nhé.',
                                 rate, voice=voice)
        result = dict(audio_path=str(audio.relative_to(root)), duration=duration, voice=voice, rate=rate)
        store.atomic_write(root / 'exports' / 'sample.json', result)
        return result


def _mux(video, audio, output, duration):
    pcm = Path(output).suffix == '.mkv'
    scale = duration / _duration(video)
    if not .8 <= scale <= 1.25:
        raise WorkflowError('TIMING_MISMATCH',
            f'Thời lượng hình và lời đọc lệch quá lớn ({scale:.2f} lần). '
            'Chọn tốc độ gần với lúc thiết kế hoặc tạo thiết kế mới cho cảnh này.')
    _run([_tool('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-y', '-i', str(video), '-i', str(audio),
        '-map', '0:v:0', '-map', '1:a:0',
        '-vf', f'setpts={scale:.12f}*(PTS-STARTPTS),fps=30,setsar=1',
        '-af', 'apad', '-t', str(duration), '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
        '-pix_fmt', 'yuv420p', '-c:a', 'pcm_s16le' if pcm else 'aac',
        *([] if pcm else ['-b:a', '192k', '-movflags', '+faststart']), str(output)])


def verify_loop_seam(video_path):
    """Verify exported video ends cleanly without long trailing silence or a black final frame."""
    video_path = Path(video_path)
    probe = json.loads(_run([
        _tool('ffprobe'), '-v', 'error',
        '-show_entries', 'format=duration:stream=codec_type,duration',
        '-of', 'json', str(video_path),
    ], 30))
    duration = float(probe['format']['duration'])
    if not 0 < duration < 3600:
        raise WorkflowError('EXPORT_FAILED', 'Thời lượng media không hợp lệ.')
    streams = probe.get('streams', [])
    audio_streams = [s for s in streams if s.get('codec_type') == 'audio']
    video_streams = [s for s in streams if s.get('codec_type') == 'video']
    issues = []

    if not audio_streams:
        trailing_silence_seconds = round(duration, 4)
        issues.append('Video không có luồng âm thanh.')
    else:
        raw_audio_dur = audio_streams[0].get('duration')
        audio_dur = float(raw_audio_dur) if raw_audio_dur not in (None, 'N/A') else duration
        log = _run([_tool('ffmpeg'), '-hide_banner', '-nostats', '-i', str(video_path),
                    '-vn', '-af', SILENCE_FILTER, '-f', 'null', '-'], 60, include_stderr=True)
        intervals = _silence_intervals(log, audio_dur)
        if intervals and intervals[-1][1] >= audio_dur - .05:
            trailing = max(0., duration - intervals[-1][0])
        elif duration - audio_dur > .05:
            trailing = max(0., duration - audio_dur)
        else:
            trailing = 0.
        trailing_silence_seconds = round(trailing, 4)
        if trailing_silence_seconds > MAX_TRAILING_SILENCE:
            issues.append(
                f'Khoảng lặng cuối video quá dài ({trailing_silence_seconds:.3f}s > {MAX_TRAILING_SILENCE:.2f}s).'
            )

    if not video_streams:
        final_frame_luma = 0.0
        issues.append('Video không có luồng hình ảnh.')
    else:
        seek = max(0., duration - .25)
        stats = _run([_tool('ffmpeg'), '-hide_banner', '-loglevel', 'error',
                      '-ss', f'{seek:.6f}', '-i', str(video_path), '-an',
                      '-vf', 'format=gray,signalstats,metadata=print:file=-',
                      '-f', 'null', '-'], 60, include_stderr=True)
        yavgs = [float(m.group(1)) for m in re.finditer(r'lavfi\.signalstats\.YAVG=([-+]?\d+(?:\.\d+)?)', stats)]
        if not yavgs and seek > 0.:
            stats = _run([_tool('ffmpeg'), '-hide_banner', '-loglevel', 'error',
                          '-i', str(video_path), '-an',
                          '-vf', 'format=gray,signalstats,metadata=print:file=-',
                          '-f', 'null', '-'], 60, include_stderr=True)
            yavgs = [float(m.group(1)) for m in re.finditer(r'lavfi\.signalstats\.YAVG=([-+]?\d+(?:\.\d+)?)', stats)]
        if not yavgs:
            final_frame_luma = 0.0
            issues.append('Không đọc được độ sáng khung hình cuối.')
        else:
            final_frame_luma = round(yavgs[-1], 2)
            if final_frame_luma < MIN_FINAL_FRAME_LUMA:
                issues.append(
                    f'Khung hình cuối quá tối hoặc đen (luma={final_frame_luma:.2f} < {MIN_FINAL_FRAME_LUMA:.1f}).'
                )

    return dict(
        passed=not issues,
        duration=round(duration, 4),
        trailing_silence_seconds=trailing_silence_seconds,
        final_frame_luma=final_frame_luma,
        issues=issues,
    )


def build_loop_preview(video_path, output_path, loops=2):
    """Create a 2-loop concatenated MP4 for checking seamless end-to-start loop playback."""
    video_path = Path(video_path)
    output_path = Path(output_path)
    if loops < 2:
        raise WorkflowError('INVALID_INPUT', 'Số vòng lặp xem trước phải >= 2.')
    _duration(video_path)
    streams = json.loads(_run([_tool('ffprobe'), '-v', 'error', '-show_entries',
        'stream=codec_type', '-of', 'json', str(video_path)], 30)).get('streams', [])
    has_audio = any(s.get('codec_type') == 'audio' for s in streams)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(f'.{output_path.stem}.{uuid.uuid4().hex}.partial.mp4')
    inputs = []
    for _ in range(loops):
        inputs.extend(['-i', str(video_path)])
    if has_audio:
        pads = ''.join(f'[{i}:v:0][{i}:a:0]' for i in range(loops))
        filter_complex = f'{pads}concat=n={loops}:v=1:a=1[v][a]'
        maps = ['-map', '[v]', '-map', '[a]', '-c:a', 'aac', '-b:a', '192k']
    else:
        pads = ''.join(f'[{i}:v:0]' for i in range(loops))
        filter_complex = f'{pads}concat=n={loops}:v=1:a=0[v]'
        maps = ['-map', '[v]']
    try:
        _run([_tool('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-y',
              *inputs, '-filter_complex', filter_complex, *maps,
              '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
              '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(temporary)])
        os.replace(temporary, output_path)
    finally:
        temporary.unlink(missing_ok=True)
    return output_path


def _verify_long_export(video):
    raw = _run([_tool('ffprobe'), '-v', 'error', '-show_entries',
                'format=duration:stream=codec_type,width,height,avg_frame_rate',
                '-of', 'json', str(video)], 30)
    info = json.loads(raw)
    streams = info['streams']
    picture = next((s for s in streams if s['codec_type'] == 'video'), {})
    if ((picture.get('width'), picture.get('height'), picture.get('avg_frame_rate')) != (1920, 1080, '30/1')
            or not any(s['codec_type'] == 'audio' for s in streams)):
        raise WorkflowError('EXPORT_FAILED', 'MP4 cần có âm thanh và video 1920×1080 ở 30 fps.')
    LONG.require_duration(float(info['format']['duration']), 'MP4 đã mã hóa')


def _long_credits(root, directory, designs, scenes):
    from src.scene_design.media_selection import verified
    citations = []
    offset = 0
    for artifact, scene in zip(designs, scenes):
        if asset := artifact.get('media_asset'):
            verified(root, asset)
            components = store.read_json(root / asset['evidence_path']).get('components', [])
            if asset.get('kind') == 'video' and components:
                for component in components:
                    component_offset = component.get('timeline_offset', 0)
                    begin = max(asset['start'], component_offset)
                    end = min(asset['start'] + asset['excerpt'], component_offset + component['excerpt'])
                    if end > begin:
                        entry = dict(asset, **component)
                        entry.update(start=component['start'] + begin - component_offset, excerpt=end - begin,
                                     scene_id=scene['scene_id'], timeline_seconds=round(offset + begin - asset['start'], 3))
                        citations.append(entry)
            else:
                citations.append(dict(asset, scene_id=scene['scene_id'], timeline_seconds=round(offset, 3)))
        offset += scene['duration']
    script_sources = []
    with store.locked_project(root):
        project, reviews = store.load(root)
        script = wf._latest(project, 'script', None)
        research = (script or {}).get('bundle', {}).get('research.json')
        if research:
            path = store.project_path(root, research['path'])
            if store.digest(path) == research['sha256']:
                entries = store.read_json(path).get('sources', [])
                for entry in entries:
                    url = entry.get('final_url') or entry.get('url') or entry.get('requested_url')
                    if isinstance(url, str) and url.startswith('https://'):
                        script_sources.append(dict(title=entry.get('title') or url, url=url))
    sources = directory / 'media-sources.json'
    store.atomic_write(sources, dict(media=citations, research=script_sources))
    credits = directory / 'credits.md'
    lines = ['# Ghi công tư liệu', '']
    for row in citations:
        t = int(row['timeline_seconds'])
        excerpt = (f" Đoạn cắt {row['start']:g}–{row['start'] + row['excerpt']:g}s, đã tắt tiếng."
                   if row['kind'] in ('youtube', 'video') else '')
        lines.append(f"- {t // 60:02}:{t % 60:02} {row['title']} — {row['author']} "
                     f"({row['license']}). {row['source_page']}.{excerpt}")
    if script_sources:
        lines += ['', '## Nguồn nghiên cứu', '']
        lines += [f"- {row['title']} — {row['url']}" for row in script_sources]
    credits.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return dict(credits_path=str(credits.relative_to(root)), sources_path=str(sources.relative_to(root)))


def _build_export(root, selection, designs, narration, config, rate, music_track, progress):
    from src.preview import music, captions, sfx
    from src.scene_design.scene_code_pipeline import render_final
    music_selection = music.selection(music_track)
    policy = mode_of(selection)
    long_form = policy == LONG
    voice = VOICE if long_form else SHORT_VOICE
    validate_duration = long_form or config.get('_validate_video_duration', False)
    key = _hash(dict(version=SEGMENT_VERSION, selection=selection, voice=voice, rate=rate, render=config['render']))
    directory = root / 'exports' / key
    directory.mkdir(parents=True, exist_ok=True)
    ivory = not long_form and any((a.get('remotion_render') or {}).get('shorts_style') for a in designs)
    caption_version = [captions.LANDSCAPE_VERSION, 'wide-1'] if long_form else captions.VERSION
    options = {'ivory': True} if ivory else {}
    if ivory:
        caption_version = [captions.VERSION, 'ivory-1']
    output_directory = directory / ('final_' + _hash(dict(
        version=VERSION, music=music_selection, captions=caption_version, sfx=sfx.SFX_VERSION)))
    output_directory.mkdir(parents=True, exist_ok=True)
    complete = output_directory / 'manifest.json'
    if complete.exists():
        result = store.read_json(complete)
        if store.digest(root / result['path']) != result['sha256']:
            raise WorkflowError('ARTIFACT_CHANGED', 'Video xuất đã thay đổi.')
        if long_form:
            _verify_long_export(root / result['path'])
        elif validate_duration:
            SHORT.require_duration(_duration(root / result['path']), 'MP4 đã mã hóa')
        return result
    audio_inputs = {}
    if validate_duration:
        for artifact in designs:
            checkpoint()
            sid = artifact['scene_id']
            progress(f'Đo lời đọc · {sid}')
            audio_inputs[sid] = _audio(root, narration[sid], rate, require_words=True, voice=voice, **options)
        policy.require_duration(sum(_scene_duration(audio_inputs[a['scene_id']][1],
            SCENE_GAP if i < len(designs) - 1 else 0) for i, a in enumerate(designs)), 'Timeline theo giọng thật')
    scenes = []
    for index, artifact in enumerate(designs, 1):
        checkpoint()
        sid = artifact['scene_id']
        progress(f'Cảnh {index}/{len(designs)} · Tạo lời đọc')
        audio, audio_duration = audio_inputs.get(sid) or _audio(root, narration[sid], rate, require_words=True, voice=voice, **options)
        segment_dir = directory
        if long_form:
            segment_key = _hash(dict(version=SEGMENT_VERSION, sid=sid, design=artifact['sha256'],
                preview=artifact['remotion_render']['sha256'], render=config['render'],
                audio=store.digest(audio), last=index == len(designs)))
            segment_dir = root / 'exports' / 'segments' / segment_key
            segment_dir.mkdir(parents=True, exist_ok=True)
        segment = segment_dir / (sid + '.mkv')
        segment_meta = segment_dir / (sid + '.json')
        if segment.exists() and segment_meta.exists():
            info = store.read_json(segment_meta)
            if store.digest(segment) != info['sha256']:
                raise WorkflowError('ARTIFACT_CHANGED', 'Video cảnh xuất đã thay đổi.')
        else:
            progress(f'Cảnh {index}/{len(designs)} · Render Full HD')
            rendered = render_final(root, artifact, config)
            if rendered['status'] != 'success':
                raise WorkflowError('EXPORT_FAILED', rendered.get('error', 'Không render được cảnh.'))
            video = Path(rendered['video_path'])
            duration = _scene_duration(audio_duration, SCENE_GAP if index < len(designs) else 0)
            progress(f'Cảnh {index}/{len(designs)} · Ghép lời đọc')
            temporary = segment_dir / (sid + '.partial.mkv')
            _mux(video, audio, temporary, duration)
            os.replace(temporary, segment)
            info = dict(scene_id=sid, path=str(segment.relative_to(root)), audio_path=str(audio.relative_to(root)),
                duration=duration, audio_duration=audio_duration, sha256=store.digest(segment))
            store.atomic_write(segment_meta, info)
        info['words'] = store.read_json(audio.with_suffix('.json')).get('words', [])
        if not info['words']:
            raise WorkflowError('EXPORT_FAILED', 'Chưa có mốc từng từ cho phụ đề. Hãy xuất lại.')
        scenes.append(info)
    progress('Ghép các cảnh thành video MP4')
    # All paths are local generated IDs, so the concat file contains no user text.
    concat = directory / 'concat.txt'
    concat.write_text(''.join("file '" + os.path.relpath(root / s['path'], directory) + "'\n" for s in scenes))
    temporary = output_directory / 'video.partial.mp4'
    caption_path = output_directory / 'captions.ass'
    resolution = _resolution(root / scenes[0]['path'])
    caption_cues = captions.write(caption_path, scenes, narration, resolution, **({'landscape': True} if long_form else {'ivory': True} if ivory else {}))
    total_duration = sum(s['duration'] for s in scenes)
    sfx_path = output_directory / 'opening_accent.wav'
    sfx.render_opening_accent(sfx_path, _tool('ffmpeg'))
    if music_selection:
        progress('Tự cân bằng nhạc nền và lời đọc')
        if music.selection(music_track) != music_selection:
            raise WorkflowError('ARTIFACT_CHANGED', 'Bài nhạc đã thay đổi khi xuất.')
        mapping = music.mix_arguments(music.resolve(music_track), total_duration, sfx_path=sfx_path)
    else:
        mapping = sfx.mix_arguments(sfx_path, total_duration)
    try:
        _run([_tool('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0' if long_form else '1',
              '-i', str(concat), *mapping, *captions.video_arguments(caption_path),
              '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(temporary)])
        if long_form:
            _verify_long_export(temporary)
        elif validate_duration:
            SHORT.require_duration(_duration(temporary), 'MP4 đã mã hóa')
        destination = output_directory / 'video.mp4'
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    result = dict(path=str(destination.relative_to(root)), manifest_path=str(complete.relative_to(root)),
        sha256=store.digest(destination), duration=_duration(destination), voice=voice, rate=rate,
        pipeline_version=VERSION, audio_version=AUDIO_VERSION,
        resolution=_resolution(destination), scenes=scenes, selection=selection, music=music_selection,
        captions=dict(burned_in=True, path=str(caption_path.relative_to(root)),
            timing='edge_word_boundaries' if long_form else 'whisper_alignment', cues=caption_cues,
            version=captions.LANDSCAPE_VERSION if long_form else captions.VERSION),
        caption_layout=captions.layout_metrics(resolution, landscape=long_form),
        opening_sfx=dict(enabled=True, version=sfx.SFX_VERSION),
        **({} if long_form else {'loop_check': verify_loop_seam(destination)}))
    if long_form:
        result.update(_long_credits(root, output_directory, designs, scenes))
    store.atomic_write(complete, result)
    return result


def generate(root, rate=DEFAULT_RATE, music_track=None):
    from src.preview import music
    root = Path(root); _rate(rate)
    with _job_lock(root):
        selection, designs, narration, config = _snapshot(root)
        music_selection = music.selection(music_track)
        state_path = root / 'exports' / 'state.json'
        state_path.parent.mkdir(parents=True, exist_ok=True)
        saved = store.read_json(state_path) if state_path.exists() else {}
        def progress(message):
            store.atomic_write(state_path, dict(saved, status='working', progress=message, error=None))
        progress('Chuẩn bị xuất video')
        try:
            result = _build_export(root, selection, designs, narration, config, rate, music_track, progress)
            current, _, _, _ = _snapshot(root)
            if current != selection:
                raise WorkflowError('STALE_EXPORT', 'Thiết kế đã thay đổi khi xuất. Video được giữ lại; hãy xuất phiên bản hiện tại.')
            state = dict(result, status='ready', progress='Đã xuất video')
            if (music_selection is not None
                    and isinstance(saved.get('no_music'), dict)
                    and saved['no_music'].get('selection') == selection
                    and saved['no_music'].get('rate') == rate
                    and saved['no_music'].get('voice') == result['voice']
                    and saved['no_music'].get('pipeline_version') == VERSION):
                state['no_music'] = saved['no_music']
            store.atomic_write(state_path, state)
            return result
        except Exception as exc:
            store.atomic_write(state_path, dict(saved, status='failed', progress='Xuất video chưa hoàn tất', error=str(exc)))
            raise


def generate_no_music(root, rate=DEFAULT_RATE):
    root = Path(root); rate = _rate(rate)
    with _job_lock(root):
        selection, designs, narration, config = _snapshot(root)
        state_path = root / 'exports' / 'state.json'
        state_path.parent.mkdir(parents=True, exist_ok=True)
        saved = store.read_json(state_path) if state_path.exists() else {}
        def progress(message):
            store.atomic_write(state_path, dict(saved, status='working', progress=message, error=None))
        progress('Chuẩn bị xuất bản không có nhạc')
        try:
            result = _build_export(root, selection, designs, narration, config, rate, None, progress)
            current, _, _, _ = _snapshot(root)
            if current != selection:
                raise WorkflowError('STALE_EXPORT', 'Thiết kế đã thay đổi khi xuất. Video được giữ lại; hãy xuất phiên bản hiện tại.')
            store.atomic_write(state_path, dict(saved, no_music=result, status='ready',
                progress='Đã xuất bản không có nhạc (TikTok)', error=None))
            return result
        except Exception as exc:
            store.atomic_write(state_path, dict(saved, status='failed',
                progress='Xuất bản không có nhạc chưa hoàn tất', error=str(exc)))
            raise
