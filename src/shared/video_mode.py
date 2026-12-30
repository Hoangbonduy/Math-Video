"""Shared duration and canvas contracts for the two dashboard modes."""

from dataclasses import dataclass
import math

from src.shared._workflow_store import WorkflowError


@dataclass(frozen=True)
class VideoMode:
    name: str
    minimum: int
    maximum: int
    target: int

    def accepts(self, seconds):
        return (type(seconds) in (int, float) and math.isfinite(seconds)
                and self.minimum <= seconds <= self.maximum)

    def require_duration(self, seconds, label):
        if self.accepts(seconds):
            return
        if type(seconds) not in (int, float) or not math.isfinite(seconds):
            raise WorkflowError('READ_DURATION_OUT_OF_RANGE', f'{label} không có thời lượng hợp lệ.')
        adjustment = (f'thêm {self.minimum - seconds:.2f}' if seconds < self.minimum
                      else f'bớt {seconds - self.maximum:.2f}')
        raise WorkflowError('READ_DURATION_OUT_OF_RANGE',
                            f'{label} dài {seconds:.2f} giây, cần {adjustment} giây '
                            f'để vào khoảng {self.minimum}–{self.maximum} giây.')


SHORT = VideoMode('short', 25, 60, 35)
LONG = VideoMode('long', 480, 720, 600)


def mode(value='short'):
    if value == 'short':
        return SHORT
    if value == 'long':
        return LONG
    raise WorkflowError('INVALID_INPUT', 'Chế độ video phải là short hoặc long.')


def mode_of(record):
    return mode((record or {}).get('video_mode', 'short'))
