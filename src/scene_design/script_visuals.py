"""Read the approved idea visual handoff without inventing legacy state."""

import copy
import re

from src.idea.content import GLOBAL_VISUALS_SCHEMA, check_schema
from src.idea.visuals import scene_sections, validate_visuals, timeline_cells, _field
from src.shared._workflow_store import WorkflowError

VERSION = 2
INSTRUCTIONS = (
    ' APPROVED VISUAL HANDOFF: Follow visual_handoff.global_visuals (identities, construction, counts, '
    'dimensions, initial state, style, coords/units, math, invariants). Init s1 from it; later scenes start '
    'from previous_scene.end_state + scene.inherited, applying only scene.changes (intended states, explicit '
    'resets only). Map scene.timeline in order (cue, target, action, text_and_emphasis, result) using LOCAL '
    'seconds in [0,target_seconds]. Keep narration/duration immutable; end at scene.end_state. Preserve '
    'scene.acceptance_criteria for AI review, verbatim captions/numbers, and math dimensions when mapping coords.'
)


def visual_handoff(script, scene_id):
    if 'global_visuals' not in script:
        return None
    check_schema(script['global_visuals'], GLOBAL_VISUALS_SCHEMA, 'global_visuals')
    validate_visuals(script)
    scenes = script['scenes']
    index = next((i for i, scene in enumerate(scenes) if scene['scene_id'] == scene_id), None)
    if index is None:
        raise WorkflowError('INVALID_SCRIPT', 'Không tìm thấy cảnh trong khai báo hình ảnh: ' + scene_id)
    inheritance, timeline, criteria = scene_sections(scenes[index]['visual_intent'])
    events = []
    for line in timeline.splitlines():
        if not line.strip() or line.startswith('Kết cảnh:'):
            continue
        cells = timeline_cells(line)
        events.append(dict(zip(('cue', 'target', 'action', 'text_and_emphasis', 'result'), cells)))
    previous = None
    if index:
        previous_timeline = scene_sections(scenes[index - 1]['visual_intent'])[1]
        previous = dict(scene_id=scenes[index - 1]['scene_id'],
                        end_state=_field(previous_timeline, 'Kết cảnh'))
    return dict(schema_version=VERSION, global_visuals=copy.deepcopy(script['global_visuals']),
                previous_scene=previous,
                scene=dict(scene_id=scene_id, inherited=_field(inheritance, 'Kế thừa'),
                           changes=_field(inheritance, 'Thay đổi'), timeline=events,
                           end_state=_field(timeline, 'Kết cảnh'),
                           acceptance_criteria=[line[2:].strip() for line in criteria.splitlines()
                                                if line.startswith('- ')]))


def with_visual_handoff(context):
    script = context.get('script') or {}
    if 'global_visuals' in script:
        handoff=visual_handoff(script,context['scene']['scene_id'])
    else:
        handoff=context.get('visual_handoff')
    if handoff is None:
        return context
    if 'global_visuals' in script:
        return dict(context, script={k: v for k, v in script.items() if k != 'global_visuals'}, visual_handoff=handoff)
    return dict(context,visual_handoff=handoff)


def messages(instruction, context):
    context = with_visual_handoff(context)
    if context.get('visual_handoff'):
        instruction += INSTRUCTIONS
    return instruction, context


def validate_plan_criteria(plan, context):
    handoff = with_visual_handoff(context).get('visual_handoff')
    if handoff:
        actual = {criterion for beat in plan['beats'] for criterion in beat['criteria']}
        missing = set(handoff['scene']['acceptance_criteria']) - actual
        if missing:
            raise WorkflowError('INVALID_SCENE_DESIGN',
                                'Storyboard bỏ tiêu chí hình ảnh đã duyệt: ' + '; '.join(sorted(missing)))
    return plan
