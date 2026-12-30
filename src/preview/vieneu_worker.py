"""Synthesize and time Shorts narration in the local VieNeu-TTS environment."""
from difflib import SequenceMatcher
import json
from pathlib import Path
import subprocess
import sys
import unicodedata
import wave


def normalized(token):
    return ''.join(char for char in token.casefold() if char.isalnum())


def align(text, recognized, duration):
    tokens = text.split()
    matcher = SequenceMatcher(None, [normalized(token) for token in tokens],
                              [normalized(word.word) for word in recognized], autojunk=False)
    anchors = {}
    for original, spoken, count in matcher.get_matching_blocks():
        for offset in range(count):
            word = recognized[spoken + offset]
            if word.end > word.start:
                anchors[original + offset] = (word.start, min(word.end, duration))
    timed = []
    index, start = 0, 0.
    for stop, (next_start, next_end) in sorted(anchors.items()) + [(len(tokens), (duration, duration))]:
        pending = tokens[index:stop]
        total = sum(len(token) for token in pending)
        for token in pending:
            end = start + max(0., next_start - start) * len(token) / total
            timed.append((token, start, end))
            start = end
            total -= len(token)
        if stop < len(tokens):
            timed.append((tokens[stop], next_start, next_end))
        index, start = stop + 1, next_end
    return [dict(text=token, offset=round(start * 10_000_000), duration=round((end - start) * 10_000_000))
            for token, start, end in timed if end > start]


def main():
    from faster_whisper import WhisperModel
    import numpy as np
    from vieneu import Vieneu

    output, native, ffmpeg, tempo = sys.argv[1:]
    text = unicodedata.normalize('NFC', ' '.join(json.load(sys.stdin).split()))
    tts = Vieneu()
    tts.save(tts.infer(text=text), native)
    subprocess.run([ffmpeg, '-v', 'error', '-y', '-i', native, '-af', f'atempo={tempo}',
                    '-c:a', 'pcm_s16le', output], check=True)
    with wave.open(output) as audio:
        duration = audio.getnframes() / audio.getframerate()
    model = WhisperModel('small', device='cpu', compute_type='int8', local_files_only=True)
    pcm = subprocess.check_output([ffmpeg, '-v', 'error', '-i', output,
                                   '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'])
    waveform = np.frombuffer(pcm, dtype='<f4')
    segments, _ = model.transcribe(waveform, language='vi', word_timestamps=True)
    words = align(text, [word for segment in segments for word in segment.words], duration)
    Path(output).with_suffix('.json').write_text(json.dumps(words, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
