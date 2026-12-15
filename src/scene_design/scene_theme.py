"""Resolution-independent render settings; no external execution policy."""
import copy

FRAME_WIDTH, FRAME_HEIGHT = 9.0, 16.0
SAFE_X, SAFE_TOP, SAFE_BOTTOM = .55, .55, 1.5
SAFE_WIDTH, SAFE_HEIGHT, MIN_FONT_SIZE = 7.9, 13.95, 22
PREVIEW_RESOLUTION, FINAL_RESOLUTION, FPS = (360, 640), (1080, 1920), 30

TITLE_END_FRAME = 90
HERO_SPRING_FRAMES = 12
PACING_CHANGE_FRAMES = (75, 90)

THEMES = {
    'math_logic': {'center': '#1E293B', 'edge': '#0B1120'},
    'psychology_brain': {'center': '#312E81', 'edge': '#100B24'},
    'everyday_physics': {'center': '#164E63', 'edge': '#071521'},
}

SHORTS_SAFE_ZONE = {
    '900x1600': {
        'width': 900,
        'height': 1600,
        'x_min': 55,
        'x_max': 783,
        'y_min': 55,
        'y_max': 1250,
        'left': 55,
        'right_margin': 117,
        'top': 55,
        'bottom_margin': 350,
        'hook_title_top': 180,
        'hook_title_top_range': [150, 267],
        'hook_title_font_size': 56,
        'hook_title_font_range': [54, 60],
    },
    '1080x1920': {
        'width': 1080,
        'height': 1920,
        'x_min': 66,
        'x_max': 940,
        'y_min': 66,
        'y_max': 1500,
        'left': 66,
        'right_margin': 140,
        'top': 66,
        'bottom_margin': 420,
        'hook_title_top': 216,
        'hook_title_top_range': [180, 320],
        'hook_title_font_size': 67,
        'hook_title_font_range': [64, 72],
    },
}


def profile():
    return dict(
        logical_width=900,
        logical_height=1600,
        render_engine="remotion",
        frame_width=FRAME_WIDTH,
        frame_height=FRAME_HEIGHT,
        safe_width=SAFE_WIDTH,
        safe_height=SAFE_HEIGHT,
        safe_bounds=[-3.95, 3.95, -6.5, 7.45],
        min_font_size=MIN_FONT_SIZE,
        preview_resolution=list(PREVIEW_RESOLUTION),
        final_resolution=list(FINAL_RESOLUTION),
        fps=FPS,
        duration_tolerance_frames=2,
        themes=copy.deepcopy(THEMES),
        shorts_safe_zone=copy.deepcopy(SHORTS_SAFE_ZONE),
        title_end_frame=TITLE_END_FRAME,
        hero_spring_frames=HERO_SPRING_FRAMES,
        pacing_change_frames=list(PACING_CHANGE_FRAMES),
    )


def render_profile(config, final=False):
    return dict(
        config,
        resolution=list(FINAL_RESOLUTION if final else PREVIEW_RESOLUTION),
        fps=FPS,
        frame_height=FRAME_HEIGHT,
    )
