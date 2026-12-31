"""Versioned art direction for code-only, portrait Shorts."""
import copy
import hashlib
import re
from pathlib import Path

from src.scene_design import scene_contract as contract
from src.shared._workflow_store import WorkflowError

STYLE = 'ivory-25d-v1'
MARKER = '// axiora:ivory-25d-v1\n'
LIBRARY = Path(__file__).resolve().parents[2] / 'remotion/src/shorts'
COMPONENTS = ['Camera', 'Shot', 'Street', 'Character', 'Shadow', 'Measure', 'Material',
              'ease', 'reaction', 'palette']
PROFILE = dict(style=STYLE, background='#F8F7F2', ink='#10243E', muted='#405675',
               accent='#00796B', tint='#BFE8DF', action='#F59E42', warning='#C94B45',
               compare='#7961B5', fps=30, pacing=[45, 75], safe=[55, 160, 783, 1152])
# Stable casting by narrative role, independent of scene generation order.
CAST = {
    'lead': dict(skin='#EDAA79', coat='#FAF8EA', hair='#322B39', hat='#233B64', scarf='#B73D45'),
    'friend': dict(skin='#C57E59', coat='#00796B', hair='#3A2438'),
    'observer': dict(skin='#E8B598', coat='#7961B5', hair='#382836'),
}

DIRECTION = """Code-only 2.5D animated explainer. Follow visual_profile and character_registry even on repairs.
The film must read on mute without subtitles. Use a single visual focus. Animate a concrete cause,
interaction and consequence. Keep the answer and all clues identifying it off screen until the planned
reveal, including titles and props. A reaction can be the opening consequence. Let viewers predict
again after a first result where relevant. No slide decks, repeated info cards, static presenter,
fade-only transitions, whole-scene shaking or cosmetic zoom. Use action cuts and motivated changes
of camera distance, not a mandatory cut per beat. Stage life scenes with perspective, foreground
occlusion, midground action, quieter background, local gradients, contact shadows and parallax.
Always leave ivory negative space, including night scenes. Never cover the stage with a dark or
full-screen colored background. Lock the camera and scale during measurement. Show assumptions
before a probability, animate outcomes separately and label deliberate changes as illustrative.
Characters retain silhouette, proportions, costume and colors. Use the registry when applicable,
personalize anatomy and props to the story. Explicit script identity details override wardrobe defaults. Stagger gaze, face, head, shoulders and hands. Show
objects respond to contact. Keep text and labels still outside camera movement. No external assets.
"""
PLAN = DIRECTION + """
For each beat specify framing, action cut or continued view, what remains hidden and when it may
appear (use 'none' if irrelevant). Include observable motion and reveal order in criteria. Cover
the scene continuously with consecutive beats, using word_cues (local seconds) when present.
Describe shot changes within the same scene. No need to add characters to mathematical diagrams.
"""
CODE = DIRECTION + """
Use frame-driven React SVG/CSS or a deterministic Canvas redrawn from frame, no external assets.
Use the enhanced ./kit API below. StageBackground is already supplied by the renderer. Never draw
an opaque full-frame backdrop. shot_plan frame ranges are local and end-exclusive. Keep the active
subject tracked with data-object-id. Use meaningful state changes between cuts.
Camera x?,y? (pan offsets), zoom?, locked?, back?, front? wraps SVG children in 900x1600, around
(450,800). Street near? draws SVG urban scenery. Shot start,end selects children by absolute local
frame. Character SVG props id,x,y (feet), scale? (400 units tall), skin?,coat?,hair?,hat?,scarf?
as CSS colors, gaze/turn/shoulders? -1..1, lean? degrees, walk? radians, talk?/back? boolean,
arms?/elbows? pairs in degrees, mood? calm|joy|surprise|doubt|confused|focus|aha. Use unique IDs.
Shadow x,y,r,lift?; Material id,color inside defs; Measure id,x,y,width draws a labeled px ruler.
ease(frame,start,end) returns 0..1; reaction(frame,cue) returns {gaze,turn,shoulders,lift}.
For other scenes design bespoke layered SVG and dynamic geometry. No CSS keyframes or timers.
"""
REVIEW = DIRECTION + """
Evaluate the rendered frames independently of the narration. Report static slide sequences,
premature clues, identity drift, floating props, false motion, dark backdrops, or impossible
comparisons with the affected beat and object. A deliberate pause to predict is acceptable.
"""


def validate_art(source):
    if re.search(r'<(?:img|image|video|Img|OffthreadVideo)\b|\bstaticFile\s*\(|data:image/|url\(\s*["\x27]?(?:https?:|//|data:)', source, re.I):
        raise WorkflowError('INVALID_SCENE_CODE', 'Shorts 2.5D dùng hình vẽ bằng code, không nhúng ảnh hoặc video.')


def character_registry(script_sha):
    """Choose stable wardrobe variants even when generating scenes out of order."""
    ensemble = copy.deepcopy(CAST)
    seed = int(hashlib.sha256(script_sha.encode()).hexdigest()[:4], 16)
    ensemble['lead']['coat'] = ('#FAF8EA','#A4D9DE','#EDB65B','#DBD4F5')[seed % 4]
    if seed % 3:
        ensemble['lead'].pop('hat')
    if seed % 5:
        ensemble['lead'].pop('scarf')
    return ensemble


def library_hash():
    digest = hashlib.sha256()
    for path in sorted(LIBRARY.glob('*.ts*')):
        digest.update(path.name.encode() + b'\0' + path.read_bytes())
    return digest.hexdigest()


def planner_schema(base):
    schema = copy.deepcopy(base)
    beat = schema['properties']['beats']['items']
    for key in ('framing', 'transition', 'reveal'):
        beat['properties'][key] = dict(type='string', minLength=1)
        beat['required'].append(key)
    return schema


def unpack(result, context, base):
    contract.structure(result, planner_schema(base), 'shorts_plan')
    result = copy.deepcopy(result)
    shots = []
    previous = 0
    for beat in result['beats']:
        start, end = (round(beat[k]*30) for k in ('start','end'))
        if start != previous or end <= start:
            raise WorkflowError('INVALID_SCENE_DESIGN', 'Shots must be consecutive and non-empty')
        if any(not beat[k].strip() for k in ('transition','framing','reveal','motion')):
            raise WorkflowError('INVALID_SCENE_DESIGN', 'Missing camera, transition, reveal or action')
        shots.append(dict(beat_id=beat['id'], start=start, end=end, action=beat['motion'],
                          **{key:beat.pop(key) for key in ('framing','transition','reveal')}))
        previous = end
    if previous != round(context['target_seconds']*30):
        raise WorkflowError('INVALID_SCENE_DESIGN', 'Shots must cover the narration')
    context['shot_plan'] = shots
    return result


def audit_preview(path, fps):
    """Check encoded pixels even with the optional vision reviewer switched off."""
    import av
    from PIL import ImageChops

    total = paper = 0
    previous = None
    last_change = longest = still_start = 0
    with av.open(str(path)) as video:
        for i, frame in enumerate(video.decode(video=0)):
            if i % 5:
                continue
            thumb = frame.to_image().resize((36, 64))
            total += 1
            # Allow chroma subsampling and local scenery/foreground occlusion.
            if sum(max(abs(r-248), abs(g-247), abs(b-242)) <= 10
                   for r,g,b in (thumb.get_flattened_data() if hasattr(thumb, "get_flattened_data") else thumb.getdata())) >= 115:
                paper += 1
            if previous is None or ImageChops.difference(thumb, previous).convert('L').getextrema()[1] > 14:
                previous = thumb
                last_change = i
            if i-last_change > longest:
                longest, still_start = i-last_change, last_change
    issues = []
    if total and paper / total < .85:
        issues.append(dict(category='layout', time=0, object_ids=[],
            problem='Nền trắng ngà bị che trong phần lớn khung hình của một đoạn.',
            fix='Bỏ nền phủ kín, giữ khoảng trống #F8F7F2 quanh chủ thể.'))
    if longest > fps*3:
        issues.append(dict(category='meaning', time=still_start/fps, object_ids=[],
            problem=f'Hình gần như đứng yên {longest/fps:.1f} giây.',
            fix='Thể hiện diễn biến qua chủ thể, phản ứng hoặc thay đổi điều kiện.'))
    return issues
