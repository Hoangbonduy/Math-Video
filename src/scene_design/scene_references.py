"""Version-labelled Remotion recipes and locally installed API exports."""
from pathlib import Path
import re
from src.scene_design import remotion_runtime, scene_theme, media_scene
from src.shared._workflow_store import WorkflowError

RECIPES = {
    'parameter_geometry': 'Derive SVG vertices, curve, tangent and readout from one frame-dependent parameter.',
    'group_motion': 'Use an SVG g or positioned div to move semantic parts together; track labels separately.',
    'comparison': 'Stack two compact matching-scale panels inside the portrait safe area.',
    'formula_steps': 'Render Formula with KaTeX and explicit timed steps; fade/translate using frame interpolation.',
    'explanatory_motion': 'Show a concrete anchor at frame zero; meaningful motion before 0.8s; useCurrentFrame drives every state.',
    'hook_frame_zero': 'Use StageBackground, a legible 1-2 line title (hide by frame 90), contrast then action then consequence in the first three seconds, and HeroSpring (opacity 1 at frame 0, scale 0.85->1.0 in 12 frames) so the situation is mute-readable at frame 0.',
    'simulation_comparison': 'Simulate cause, process and outcome in one shared reference frame with matching-scale panels, meaningful visual changes every 45-75 frames after the hook, and optional CitationBadge (60-90 frames).',
    'loop_return': 'In closing scenes, place side-by-side results inside Shorts safe margins and transition the layout back toward opening_scene_in_video for a seamless loop.',
}
REFERENCE_VERSION = 6
COMPONENTS = ['Text', 'Formula', 'Panel', 'StageBackground', 'HookTitle', 'HeroSpring', 'CitationBadge']
APIS = {'AbsoluteFill', 'Sequence', 'Series', 'useCurrentFrame', 'useVideoConfig', 'interpolate', 'interpolateColors', 'spring', 'Easing', 'Img', 'staticFile', 'Composition', 'registerRoot', 'random'}


def parse_api_name(name):
    if not isinstance(name, str) or not re.fullmatch(r'(?:remotion\.|kit\.)?[A-Za-z][A-Za-z0-9]*', name):
        raise WorkflowError('INVALID_SCENE_REFERENCE', 'Use a public Remotion or kit API name: ' + str(name))
    parts = name.split('.')
    return (parts[0] if len(parts) > 1 else 'auto'), [parts[-1]]


def validate_request(api_names, recipe_ids):
    if not isinstance(api_names, list) or not 1 <= len(api_names) <= 16:
        raise WorkflowError('INVALID_SCENE_REFERENCE', 'Expected 1..16 API names')
    for name in api_names:
        parse_api_name(name)
    if not isinstance(recipe_ids, list) or any(x not in RECIPES for x in recipe_ids):
        raise WorkflowError('INVALID_SCENE_REFERENCE', 'Select recipe_ids from system_capabilities.recipes')


def _inspect(names):
    installed = remotion_runtime._run(['-e', "console.log(JSON.stringify(Object.keys(require('remotion'))))"])
    return {
        name: dict(
            available=(parse_api_name(name)[1][0] in installed or parse_api_name(name)[1][0] in COMPONENTS),
            module='remotion' if parse_api_name(name)[1][0] in installed else './kit',
        )
        for name in names
    }


def capabilities():
    runtime = remotion_runtime.info()
    return dict(
        runtime=runtime,
        frame_contract=media_scene.canvas_profile(),
        recipes=RECIPES,
        components=COMPONENTS,
        component_apis=_inspect(COMPONENTS),
        apis=sorted(APIS),
        imports=['react', 'remotion', './kit'],
        reference_rule='Use the installed Remotion version. Canvas is always 900x1600 logical CSS pixels; frame/fps drives deterministic motion. GeneratedScene is a named React component export.',
    )


def lookup(api_names, recipe_ids):
    validate_request(api_names, recipe_ids)
    inspected = _inspect(api_names)
    doc = remotion_runtime.PROJECT / 'references/remotion/INDEX.md'
    return dict(
        schema_version=REFERENCE_VERSION,
        installed_apis={x: inspected[x] for x in api_names},
        recipes={x: RECIPES[x] for x in recipe_ids},
        references=[dict(path='remotion/INDEX.md', version=remotion_runtime.info()['version'], content=re.sub(r'\n{3,}', '\n\n', doc.read_text()).strip())],
        missing=[x for x in api_names if not inspected[x]['available']],
    )
