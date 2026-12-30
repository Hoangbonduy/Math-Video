"""Only the requested frame-zero heuristic is ignored by scene checks."""
import copy
import pytest
from src.scene_design.scene_evidence import build_checks

FRAME_ZERO = dict(category='layout', time=0, object_ids=['hero'],
    problem='Frame 0 has hidden hero/subject objects (possible accidental fade-in from opacity 0)',
    fix='Keep main visuals and hero subject visible with opacity: 1 at frame 0')


def check(issues):
    metadata = dict(video=dict(layout_telemetry=dict(issues=issues, checked_frames=301)))
    before = copy.deepcopy(metadata)
    motion, render = build_checks(dict(video={}), metadata, dict(duration=10))
    assert metadata == before
    assert render['layout_checks'] is motion
    return motion


def test_frame_zero_visibility_is_a_nonblocking_warning():
    result = check([FRAME_ZERO])
    assert result['passed']
    assert result['issues'] == []
    assert result['warnings'] == [FRAME_ZERO]


@pytest.mark.parametrize('problem', [
    'Visible object extends beyond frame (e.g. t=0.27s..3.53s)',
    'No visible content has data-object-id tracking at frame 0',
    'Hero becomes hidden at frame 120',
])
def test_other_errors_still_block_repairs(problem):
    other = dict(category='layout', time=0, object_ids=['hero'], problem=problem, fix='Fix')
    result = check([FRAME_ZERO, other])
    assert not result['passed']
    assert result['issues'] == [other]
    assert result['warnings'] == [FRAME_ZERO]
