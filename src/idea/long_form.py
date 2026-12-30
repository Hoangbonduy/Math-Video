"""Compact chapter and scene handoff. The model returns sentence indices."""

import json

from src.idea.content import SCRIPT_SCHEMA, _TEXT, _object, check_schema, prompt_sources
from src.idea.guidelines import user_idea_source
from src.idea.narration import _sentences
from src.shared._workflow_store import WorkflowError

EDITORIAL_SCHEMA = _object(dict(SCRIPT_SCHEMA['properties'],
    claims=dict(SCRIPT_SCHEMA['properties']['claims'], minItems=0)))
HANDOFF_SCHEMA = _object(dict(scenes=dict(type='array', minItems=1, items=_object(dict(
    end_sentence=dict(type='integer', minimum=1),
    chapter=_TEXT, visual_intent=_TEXT,
    claim_refs=dict(type='array', items=_TEXT),
    mode=dict(type='string', enum=['auto', 'image', 'youtube', 'video', 'animation']),
    queries=dict(type='array', maxItems=2, items=_TEXT),
)))))


def narration_prompt(topic, brief, sources, guidelines, **context):
    return [
        dict(role='system', content=guidelines + '\nViết một lời dẫn hoàn chỉnh theo chương, không ghi tiêu đề chương '
             'trong lời đọc. Hướng tới 10 phút. Trả title, main_idea, narration, claims với các '
             'trích dẫn nguyên văn từ nguồn đã cung cấp. Giữ câu văn tự nhiên.'),
        dict(role='user', content=json.dumps(dict(topic=topic, brief=brief,
             sources=prompt_sources(topic, brief, sources), user_idea_source=user_idea_source(brief),
             **context), ensure_ascii=False)),
    ]


def handoff_prompt(draft, guidelines):
    return [
        dict(role='system', content=guidelines + '\nChỉ trả danh sách cảnh. end_sentence là chỉ số câu cuối '
             'tính từ 1. Đánh dấu chương, ý đồ hình, thay đổi hình dự kiến, claim_refs, loại tư liệu và '
             'tối đa hai từ khóa tìm bằng tiếng Anh. Chọn animation nếu cần mô phỏng chính xác. '
             'Không chép lại lời dẫn.'),
        dict(role='user', content=json.dumps(dict(
            sentences=dict(enumerate(_sentences(draft['narration']), 1)),
            claims=draft['claims']), ensure_ascii=False)),
    ]


def materialize_handoff(draft, response):
    check_schema(response, HANDOFF_SCHEMA)
    narration = draft['narration'].strip()
    sentences = _sentences(narration)
    offsets = []
    cursor = 0
    for sentence in sentences:
        start = narration.index(sentence, cursor)
        cursor = start + len(sentence)
        offsets.append(cursor)
    script = {k: draft[k] for k in ('title', 'main_idea', 'claims')}
    script['scenes'] = []
    media = {}
    previous = start = 0
    for index, row in enumerate(response['scenes'], 1):
        end = row['end_sentence']
        if not previous < end <= len(sentences):
            raise WorkflowError('INVALID_SCRIPT', 'Ranh giới câu của các cảnh phải tăng theo thứ tự.')
        sid = f's{index}'
        script['scenes'].append(dict(scene_id=sid, narration=narration[start:offsets[end - 1]].strip(),
                                     visual_intent=row['visual_intent'], claim_refs=row['claim_refs']))
        media[sid] = {key: row[key] for key in ('chapter', 'mode', 'queries')}
        previous, start = end, offsets[end - 1]
    if previous != len(sentences):
        raise WorkflowError('INVALID_SCRIPT', 'Bước chia cảnh chưa bao phủ hết lời dẫn.')
    return script, media


def read_world_model(path):
    """Read the checked-in editorial script without adding stage directions to speech."""
    import re

    document = path.read_text(encoding='utf-8')
    sections = []
    chapter = ''
    current = None
    for line in document.splitlines():
        if line.startswith('## Nguồn'):
            break
        if line.startswith('## '):
            chapter = line[3:].strip()
            current = None
        elif line.startswith('### '):
            current = dict(chapter=chapter, time=line[4:].strip(), narration=[], visual_intent='')
            sections.append(current)
        elif current is not None and line.startswith('> '):
            current['visual_intent'] = line[2:].strip()
        elif current is not None and line.strip():
            current['narration'].append(line.strip())
    if not sections or any(not (s['narration'] and s['visual_intent']) for s in sections):
        raise WorkflowError('INVALID_SCRIPT', 'Tài liệu World Model thiếu lời đọc hoặc ý đồ cảnh.')
    photo_queries = {
        '01:00': ['robotic hand laboratory'], '01:30': ['File:Library Books Bookshelves (Unsplash).jpg'],
        '03:30': ['robot camera'], '05:00': ['robot gripper'], '06:00': ['File:Adidas soccer ball on a grass pitch (Unsplash).jpg'],
        '08:00': ['robot gripper', 'city street'],
    }
    media = {}
    scenes = []
    for index, section in enumerate(sections, 1):
        sid = f's{index}'
        start = section['time'].split('–')[0]
        queries = photo_queries.get(start, [])
        media[sid] = dict(chapter=section['chapter'], mode='image' if queries else 'animation', queries=queries)
        scenes.append(dict(scene_id=sid, narration=' '.join(section['narration']),
                           visual_intent=section['visual_intent'], claim_refs=[]))
    sources = [dict(source_id=f'editorial_{i}', title=title, url=url)
               for i, (title, url) in enumerate(re.findall(r'\[([^\]]+)\]\((https://[^)]+)\)',
                                                           document.split('## Nguồn', 1)[-1]), 1)]
    return dict(title='World Model — AI có kịp cứu chiếc cốc?',
                main_idea='Máy dự đoán hệ quả của từng hành động trước khi điều khiển robot.',
                claims=[], scenes=scenes), media, sources


def import_world_model(root):
    """Offer the project's editorial document for approval through the normal dashboard."""
    from src.idea.content import markdown
    from src.shared import _workflow_store as store, workflow as wf
    from src.shared.paths import PROJECT_ROOT

    script, media, sources = read_world_model(PROJECT_ROOT / 'docs/world-model-long-form.md')
    with store.locked_project(root):
        project, reviews = wf._load(root)
        if (project.get('video_mode') != 'long' or project['stage'] != 'script'
                or wf._latest(project, 'script', None)):
            raise WorkflowError('WRONG_STAGE', 'Dùng dự án video dài mới để nhập kịch bản World Model.')
        version = wf._next_version(project, 'script', None)
        brief = project['brief']
        narration = ' '.join(s['narration'] for s in script['scenes'])
        units = len(narration.split())
        duration = dict(estimated_seconds=units / brief['read_units_per_second'],
                        whitespace_units=units, narration=narration, estimate_only=True)
        bundle = {}
        folder = 'imports/world-model/' + version
        for name, payload in (
                ('script.json', dict(script=script, scene_media=media, brief=brief, duration_estimate=duration)),
                ('research.json', dict(sources=sources))):
            relative = folder + '/' + name
            digest = store.materialize(root, relative, content=json.dumps(payload, ensure_ascii=False).encode())
            bundle[name] = dict(path=relative, sha256=digest)
        script_path = folder + '/script.md'
        store.materialize(root, script_path, content=markdown(script, sources, duration).encode())
        wf._submit(root, project, reviews, 'script', version, root / script_path, None,
                   [s['scene_id'] for s in script['scenes']])
        wf._latest(project, 'script', None).update(origin='editorial_import', bundle=bundle, duration_estimate=duration)
        wf._save(root, project, reviews)
