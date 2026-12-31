"""Burn readable Vietnamese narration captions into the exported picture."""
import math
import re
import unicodedata
from pathlib import Path

VERSION = 4
LANDSCAPE_VERSION = 3
BASE_WIDTH, BASE_HEIGHT = 1080, 1920
BASE_FONT_SIZE = 58
BASE_MARGIN_L = 60
BASE_MARGIN_R = 148
BASE_MARGIN_V = 356
MIN_CUE_WORDS = 4
MAX_CUE_WORDS = 9
_PUNCTUATION_RE = re.compile(r'[.!?;,:…]["”’)\]]*$')


def _nfc(text):
    return unicodedata.normalize('NFC', text)


def layout_metrics(resolution, *, landscape=False):
    """Compute Shorts safe-zone ASS typography and margins for (width, height)."""
    width, height = int(resolution[0]), int(resolution[1])
    if landscape:
        horizontal = max(4, round(width * .08))
        return dict(font_size=max(12, round(height * .05)), margin_l=horizontal,
                    margin_r=horizontal, margin_v=max(4, round(height * .05)),
                    max_text_width=max(1, width - horizontal * 2))
    scale = min(width / BASE_WIDTH, height / BASE_HEIGHT)
    font_size = max(12, round(BASE_FONT_SIZE * scale))
    margin_l = max(4, round(width * BASE_MARGIN_L / BASE_WIDTH))
    margin_r = max(4, round(width * BASE_MARGIN_R / BASE_WIDTH))
    margin_v = max(4, round(height * BASE_MARGIN_V / BASE_HEIGHT))
    max_text_width = max(1, width - margin_l - margin_r)
    return dict(
        font_size=font_size,
        margin_l=margin_l,
        margin_r=margin_r,
        margin_v=margin_v,
        max_text_width=max_text_width,
    )


def _fits_two_lines(words, metrics):
    # Guard tiny test fixtures (e.g. 64x64) where font_size is clamped at 12.
    line_budget = max(metrics['max_text_width'], metrics['font_size'] * 10)
    if metrics.get('shorts'):
        # Allow a break only between words. Reserve space for bold glyphs and outlines.
        def fits(part):
            return len(' '.join(part)) * metrics['font_size'] * .68 <= line_budget - 12
        return fits(words) or any(fits(words[:i]) and fits(words[i:]) for i in range(1, len(words)))
    estimated_px = len(' '.join(words)) * metrics['font_size'] * 0.58
    return estimated_px <= line_budget * 1.80


def _split_span(span, word_text, metrics):
    n = len(span)
    if n <= 1:
        return [span]
    k = max(1, math.ceil(n / MAX_CUE_WORDS))
    while k <= n:
        base, rem = divmod(n, k)
        chunks, idx = [], 0
        for i in range(k):
            size = base + (1 if i < rem else 0)
            chunks.append(span[idx:idx + size])
            idx += size
        if all(_fits_two_lines([word_text(w) for w in c], metrics) for c in chunks) or k == n:
            return chunks
        k += 1
    return [span]


def _group_words(items, word_text, metrics):
    spans, span = [], []
    for item in items:
        span.append(item)
        if len(span) >= MIN_CUE_WORDS and _PUNCTUATION_RE.search(word_text(item)):
            spans.append(span)
            span = []
    if span:
        spans.append(span)
    groups = []
    for part in spans:
        if len(part) <= MAX_CUE_WORDS and _fits_two_lines([word_text(w) for w in part], metrics):
            groups.append(part)
        else:
            groups.extend(_split_span(part, word_text, metrics))
    return groups


def cues(scenes, narration, resolution=None, *, landscape=False):
    metrics = layout_metrics(resolution or (BASE_WIDTH, BASE_HEIGHT), landscape=landscape)
    metrics['shorts'] = not landscape
    result, offset = [], 0.
    for scene in scenes:
        timed = scene.get('words')
        scene_text = _nfc(narration[scene['scene_id']])
        if timed:
            # Preserve original punctuation while using actual spoken word boundaries.
            tokens = scene_text.split()
            expanded = []
            token_index = 0
            clean = lambda value: ''.join(c for c in value.casefold() if c.isalnum())
            for item in timed:
                parts = _nfc(item['text']).split()
                for index, part in enumerate(parts):
                    text = part
                    if token_index < len(tokens) and clean(tokens[token_index]) == clean(part):
                        text = tokens[token_index]
                        token_index += 1
                    duration = (item['end'] - item['start']) / max(1, len(parts))
                    expanded.append(dict(
                        text=_nfc(text),
                        start=offset + item['start'] + index * duration,
                        end=offset + item['start'] + (index + 1) * duration,
                    ))
            for group in _group_words(expanded, lambda w: w['text'], metrics):
                result.append(dict(
                    start=group[0]['start'],
                    end=group[-1]['end'],
                    text=' '.join(w['text'] for w in group),
                    words=group,
                ))
        else:
            words = scene_text.split()
            groups = _group_words(words, lambda w: w, metrics)
            weights = [sum(max(1, len(w)) for w in g) for g in groups]
            total = sum(weights) or 1
            elapsed = 0.
            for group, weight in zip(groups, weights):
                end = elapsed + scene['audio_duration'] * weight / total
                result.append(dict(start=offset + elapsed, end=offset + end, text=' '.join(group)))
                elapsed = end
        offset += scene['duration']
    return result


def _time(seconds):
    value = round(seconds * 100)
    hours, value = divmod(value, 360000)
    minutes, value = divmod(value, 6000)
    sec, centis = divmod(value, 100)
    return f'{hours}:{minutes:02}:{sec:02}.{centis:02}'


def write(path, scenes, narration, resolution, *, landscape=False, ivory=False):
    width, height = int(resolution[0]), int(resolution[1])
    metrics = layout_metrics((width, height), landscape=landscape)
    font_size = metrics['font_size']
    outline = max(2, round(font_size * 0.085))
    shadow = max(1, round(font_size * 0.035))
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},2,{metrics['margin_l']},{metrics['margin_r']},{metrics['margin_v']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    entries = cues(scenes, narration, resolution=(width, height), landscape=landscape)
    lines = []

    def safe(text):
        return re.sub(r'[{}\\]', '', _nfc(text)).replace('\n', ' ')

    for cue in entries:
        words = cue.get('words')
        if words:
            # Render the whole phrase for each word interval; highlight only the
            # currently spoken word (previous words return to white).
            points = sorted({cue['start'], cue['end'], *(w['start'] for w in words), *(w['end'] for w in words)})
            intervals = list(zip(points, points[1:]))
            for start, end in intervals:
                if round(end * 100) <= round(start * 100):
                    continue
                midpoint = (start + end) / 2
                text = ' '.join(('{\\1c&H00D7FF&}' + safe(w['text']) + '{\\1c&HFFFFFF&}')
                                if w['start'] <= midpoint < w['end'] else safe(w['text']) for w in words)
                lines.append(f"Dialogue: 0,{_time(start)},{_time(end)},Default,,0,0,0,,{text}\n")
        else:
            lines.append(f"Dialogue: 0,{_time(cue['start'])},{_time(cue['end'])},Default,,0,0,0,,{safe(cue['text'])}\n")
    if ivory and not landscape:
        # ASS encodes BGR. Match the active and reset colors as well as the base style.
        header = header.replace('&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000',
                                '&H003E2410,&H003E2410,&H00F2F7F8,&HCCF2F7F8')
        lines = [line.replace('&H00D7FF&', '&H6B7900&').replace('&HFFFFFF&', '&H3E2410&')
                 for line in lines]
    Path(path).write_text(header + ''.join(lines), encoding='utf-8')
    return entries


def video_arguments(path):
    escaped = str(path).replace('\\', '\\\\').replace(':', '\\:').replace("'", "'\\''")
    return ['-vf', "ass=filename='" + escaped + "'", '-c:v', 'libx264',
            '-preset', 'fast', '-crf', '18', '-pix_fmt', 'yuv420p']
