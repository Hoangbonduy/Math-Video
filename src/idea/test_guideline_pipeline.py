"""Offline acceptance/regression tests; kept in src/idea to respect the edit scope.

Run: python -m unittest src.idea.test_guideline_pipeline
"""

import copy
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.idea import guidelines as rules
from src.idea.content import writing_messages, validate_script, narration_budget, markdown
from src.idea.generation import _produce
from src.idea.narration import (PROMPT_VERSION, CRITIQUE_RULES, CRITIQUE_SCHEMA, _sentences,
    check_continuous_narration_rules, critic_messages, editing_messages,
    validate_critique, validate_editorial, validate_narration)
from src.idea.service import inputs
from src.shared import _workflow_store as store
from src.shared.ai_config import MODEL, normalize_brief
from src.shared.job_session import Session
from src.shared.review import record_review
from src.shared.workflow import create_project, get_status, run_workflow
from tests.ai_support import FakeCodex, fake_fetch, use_quote_ids

CLOSING = 'Đăng ký kênh Axiora để biết thêm chi tiết.'
QUESTION = 'Bạn cần gấp thêm mấy lần để đi xa gấp đôi?'
LINES = [
    'Một tờ giấy có thể vươn xa tới Mặt Trăng?',
    'Nhưng mỗi lần gấp, độ dày của nó lại tăng gấp đôi.',
    'Rồi đến lần 23, tờ giấy đã cao hơn Landmark 81.',
    'Cứ thế, những lần gấp tiếp theo khiến độ dày tăng nhanh.',
    'Đến lần 25, nó đã vượt qua cả đỉnh Fansipan.',
    'Rồi khoảng cách giữa các mốc tiếp tục giãn ra rất nhanh.',
    'Vậy đến lần 42, độ dày ấy đã vượt tới Mặt Trăng.',
    'Nhưng ngoài đời, tờ giấy sẽ kẹt sau vài lần gấp.',
    QUESTION,
    CLOSING,
]
GOAL = '\n'.join([
    '1. Hook: ' + LINES[0], '2. Xuất phát: Gấp đôi độ dày.',
    '3. Leo: Landmark 81 rồi Fansipan.', '4. Payoff: Vượt Mặt Trăng.',
    '5. Twist + Câu hỏi cuối: ' + LINES[-3] + ' ' + QUESTION + ' (đáp án: 1)',
    '6. Câu chốt: ' + CLOSING,
])
SOURCE = 'Each fold doubles the thickness. After 42 folds, 0.1 mm exceeds the distance to the Moon.'


def source_fetch(url):
    source = fake_fetch(url)
    source.update(text=SOURCE, sha256=hashlib.sha256(SOURCE.encode()).hexdigest())
    return source


def sources():
    return [dict(source_fetch(f'https://university.example/{index}'), source_id=f'source_{index+1:02}')
            for index in range(2)]


def script_fixture(with_question=True):
    lines = LINES[:] if with_question else LINES[:5] + ['Rồi cứ tiếp tục gấp, mỗi mốc mới lại xa hơn.'] + LINES[5:-2] + LINES[-1:]
    groups = [[line] for line in lines[:-3 if with_question else -2]]
    groups.append(lines[-3 if with_question else -2:])
    return dict(title='Gấp giấy', main_idea='Tăng trưởng gấp đôi',
        claims=[dict(claim_id='claim_01', statement='Gấp đôi độ dày',
                     evidence=[dict(source_id='source_01', quote='Each fold doubles the thickness.')])],
        scenes=[dict(scene_id=f's{index+1}', narration=' '.join(group),
                     visual_intent='Hiện 0,1 mm và các mốc so sánh. ' + (QUESTION if with_question else '') +
                                   ' Không hiển thị đáp án. Tờ giấy tiếp tục chuyển động khi đọc câu chốt.', claim_refs=['claim_01'])
                for index, group in enumerate(groups)])


def visual_script_fixture(script):
    script = copy.deepcopy(script)
    script['global_visuals'] = dict(
        objects='paper: một tờ giấy hình chữ nhật 2 × 3, độ dày ban đầu 0,1 mm.',
        layout='Nhìn chính diện, giấy ở giữa; chữ trắng trên nền tối.',
        math='Độ dày sau n lần gấp: 0,1 × 2^n mm; trục đứng biểu diễn mm.',
        continuity='Giữ ID paper và bộ đếm n; không reset nếu chưa ghi rõ.')
    for index, scene in enumerate(script['scenes']):
        inherited = ('Khởi tạo theo khai báo toàn cục: paper ở giữa, n = 0.' if index == 0 else
                     'Trạng thái cuối ' + script['scenes'][index - 1]['scene_id'] +
                     ': paper ở giữa, giữ bộ đếm.')
        scene['visual_intent'] = (
            '1. Kế thừa & thay đổi\nKế thừa: ' + inherited +
            '\nThay đổi: Giữ nguyên bố cục, cập nhật nhãn theo lời đọc.'
            '\n2. Timeline hình ảnh\n- Khi bắt đầu lời đọc → paper → Giữ ở giữa khung → ' +
            scene['visual_intent'] + ' → Giữ rõ nhãn và giấy.'
            '\nKết cảnh: paper ở giữa, giữ giá trị bộ đếm hiện tại.'
            '\n3. Tiêu chí đạt\n- Giấy và nhãn hiển thị rõ, không chồng chữ.'
            '\n- Hiện thông tin đúng thứ tự lời đọc, không tiết lộ đáp án.')
    return script


def draft_fixture(with_question=True):
    script = script_fixture(with_question)
    return dict(title=script['title'], main_idea=script['main_idea'], claims=script['claims'],
                narration=' '.join(scene['narration'] for scene in script['scenes']))


def brief_fixture(with_question=True):
    goal = GOAL if with_question else '\n'.join(line for line in GOAL.splitlines() if not line.startswith('5.'))
    return inputs(dict(topic='Gấp giấy', goal=goal, duration='30–60 giây'))[1]


def critique_fixture(narration=None, passed=True, *, naturalness=None, clarity=None, suggestions=None):
    n_score = (90 if passed else 70) if naturalness is None else naturalness
    c_score = (90 if passed else 70) if clarity is None else clarity
    return dict(
        naturalness_score=n_score,
        clarity_score=c_score,
        all_passed=passed,
        checks=[dict(rule=rule, passed=passed, reason='Đã kiểm tra theo guideline') for rule in CRITIQUE_RULES],
        suggestions=suggestions or ('Đã đạt ngưỡng tự nhiên và dễ hiểu.' if passed else 'Cần nối ý tự nhiên hơn cho người xem mới.'),
        summary='Đạt yêu cầu.' if passed else 'Cần viết lại cho tự nhiên và dễ hiểu hơn.',
    )


class GuidelineRouter(FakeCodex):
    def narration_fixture(self, draft, context):
        return use_quote_ids(draft_fixture(), context)

    def complete(self, payload):
        result = super().complete(payload)
        if not payload.get('search'):
            schema = payload['schema']['properties']
            if 'all_passed' in schema:
                context = json.loads(payload['messages'][1]['content'])
                narration = context['draft']['narration']
                value = critique_fixture(narration)
                expected_rules = schema['checks']['items']['properties']['rule']['enum']
                value['checks'] = [dict(rule=rule, passed=True, reason='Đã kiểm tra theo guideline') for rule in expected_rules]
            elif 'scenes' in schema:
                context = json.loads(payload['messages'][1]['content'])
                draft = context['narration_draft']
                value = script_fixture()
                value.update({key: draft[key] for key in ('title', 'main_idea', 'claims')})
                sentences = _sentences(draft['narration'])
                groups = [[sentence] for sentence in sentences[:-3]] + [sentences[-3:]]
                value['scenes'] = [dict(scene_id=f's{index+1}', narration=' '.join(group),
                    visual_intent='Hiện chữ: ' + QUESTION + ' Không hiển thị đáp án. Hình tiếp tục chuyển động trong lúc đọc câu chốt.', claim_refs=['claim_01'])
                    for index, group in enumerate(groups)]
            else:
                return result
            if 'global_visuals' in schema:
                value = visual_script_fixture(value)
            result['choices'][0]['message']['content'] = json.dumps(value, ensure_ascii=False)
        return result


class GuidelineChecks(unittest.TestCase):
    def test_only_canonical_guideline_is_loaded(self):
        with TemporaryDirectory() as temp:
            main = Path(temp) / 'guidelines' / 'guidelines.md'
            with patch.object(rules, 'GUIDELINE_PATH', main):
                with self.assertRaisesRegex(store.WorkflowError, 'GUIDELINE_MISSING'):
                    rules.load_guidelines()
                main.parent.mkdir()
                main.write_text('Quy tắc hiện tại', encoding='utf-8')
                text, digest = rules.load_guidelines()
                self.assertEqual(text, 'Quy tắc hiện tại')
                main.write_text('Quy tắc mới', encoding='utf-8')
                self.assertNotEqual(rules.load_guidelines()[1], digest)
                main.write_text('  ', encoding='utf-8')
                with self.assertRaisesRegex(store.WorkflowError, 'GUIDELINE_EMPTY'):
                    rules.load_guidelines()

    def test_goal_preserved_through_normalized_brief_and_all_prompt_phases(self):
        brief = brief_fixture()
        goal = rules.extract_goal_info(normalize_brief(brief))
        self.assertEqual(goal['final_question'], QUESTION)
        self.assertEqual(goal['forbidden_spoken_answers'], ['1'])
        self.assertEqual(len(goal['raw_lines']), 6)
        for name, messages in (('writing', writing_messages('Giấy', brief, sources())),
                               ('critic', critic_messages('Giấy', brief, draft_fixture())),
                               ('editing', editing_messages('Giấy', brief, sources(), draft_fixture()))):
            context = json.loads(messages[1]['content'])
            self.assertEqual(context['structured_goal'], goal)
            self.assertNotIn('requirements', context['brief'])
            applied = rules.load_guidelines()[0]
            if name == 'critic':
                applied = rules.guidelines_for_phase(applied, 'narration')
            elif name == 'editing':
                applied = rules.guidelines_for_phase(applied, 'draft')
            self.assertIn(applied, messages[0]['content'])
            self.assertEqual(context['narration_budget'], dict(min_units=75, max_units=282))

    def test_goal_without_question_and_parenthesized_question_mark(self):
        self.assertFalse(rules.extract_goal_info(brief_fixture(False))['has_final_question'])
        goal = GOAL.replace(QUESTION + ' (đáp án: 1)', '(ghi chú: có thể hỏi?)')
        self.assertFalse(rules.parse_idea_goal(goal)['has_final_question'])

    def test_question_mark_is_preserved_without_reading_the_answer(self):
        draft = draft_fixture()
        validate_narration(draft, sources(), brief_fixture())
        validate_narration(dict(draft, narration=draft['narration'].replace(QUESTION, 'Bạn cần gấp thêm bao nhiêu lần?')), sources(), brief_fixture())
        for text in (draft['narration'].replace(QUESTION, ''),
                     draft['narration'].replace(QUESTION, QUESTION + ' Đáp án là 1.')):
            with self.subTest(text=text), self.assertRaises(store.WorkflowError):
                validate_narration(dict(draft, narration=text), sources(), brief_fixture())
        validate_narration(draft_fixture(False), sources(), brief_fixture(False))
        with self.assertRaisesRegex(store.WorkflowError, 'không tự thêm'):
            validate_narration(draft, sources(), brief_fixture(False))

    def test_closing_paraphrases_are_reviewed_semantically(self):
        draft = draft_fixture()
        for closing in ('Đăng ký Axiora nhé.', CLOSING + ' Hết.',
                        CLOSING[:-1], 'Vậy ' + CLOSING):
            with self.subTest(closing=closing):
                validate_narration(dict(draft, narration=draft['narration'].replace(CLOSING, closing)),
                                   sources(), brief_fixture())

    def test_evidence_and_duration_checked_before_and_after_critic(self):
        draft = draft_fixture()
        wrong = copy.deepcopy(draft)
        wrong['claims'][0]['evidence'][0]['quote'] = 'invented quotation'
        with self.assertRaisesRegex(store.WorkflowError, 'verbatim'):
            validate_narration(wrong, sources(), brief_fixture())
        with self.assertRaisesRegex(store.WorkflowError, 'duration'):
            validate_narration(dict(draft, narration=CLOSING), sources(), brief_fixture())
        with self.assertRaisesRegex(store.WorkflowError, 'Tự nhiên 70%, Dễ hiểu 70%'):
            validate_critique(critique_fixture(draft['narration'], False), draft, sources(), brief_fixture())

    def test_lead_ins_and_spoken_length_are_reviewed_by_critic(self):
        # These phrases are no longer prohibited by literal phrase matching.
        for sentence in ('Cùng tìm hiểu nhé.', 'Đó là sức mạnh của phép toán.',
                         ' '.join(['tiếng'] * 17) + '.', ' '.join(['tiếng'] * 20) + '.'):
            text = draft_fixture()['narration'].replace(LINES[3], sentence)
            self.assertEqual(check_continuous_narration_rules(text, brief_fixture()), [])
        prompt = critic_messages('Giấy', brief_fixture(), draft_fixture())[0]['content']
        self.assertIn('natural_flow', prompt)
        self.assertIn('math_accuracy', prompt)
        self.assertIn('không áp giới hạn cứng số tiếng/câu', prompt)
        self.assertNotIn('8–14 tiếng', prompt)
        self.assertNotIn('tối đa 20 tiếng', prompt)

    def test_last_scene_allows_two_three_or_four_sentences(self):
        for count in (2, 3, 4):
            script = script_fixture()
            lines = LINES[:]
            if count == 2:
                script = script_fixture(False)
                brief = brief_fixture(False)
            elif count == 4:
                last = script['scenes'].pop()
                last['narration'] = script['scenes'].pop()['narration'] + ' ' + last['narration']
                last['scene_id'] = f"s{len(script['scenes'])+1}"
                script['scenes'].append(last)
                brief = brief_fixture()
            else:
                brief = brief_fixture()
            narration = ' '.join(scene['narration'] for scene in script['scenes'])
            validate_editorial(script, narration, brief)
            validate_script(script, sources(), brief)

    def test_reject_nonsequential_ids_wrong_scene_sizes_or_missing_question_visual(self):
        for mutate in (lambda s: s['scenes'][0].update(scene_id='scene_01'),
                       lambda s: s['scenes'][2].update(scene_id='s9'),
                       lambda s: s['scenes'][0].update(narration=''),
                       lambda s: s['scenes'][-1].update(narration=CLOSING),
                       lambda s: s['scenes'][-1].update(visual_intent='Chỉ có hình')):
            script = script_fixture(); mutate(script)
            with self.assertRaises(store.WorkflowError):
                validate_editorial(script, brief=brief_fixture())

    def test_slicing_preserves_every_character_and_only_sentence_boundaries(self):
        draft = draft_fixture()
        for old, new in (('Nhưng', 'Tuy nhiên'), ('gấp,', 'gấp'), ('độ dày', 'độ  dày')):
            script = script_fixture()
            script['scenes'][1]['narration'] = script['scenes'][1]['narration'].replace(old, new)
            with self.assertRaisesRegex(store.WorkflowError, 'từng ký tự'):
                validate_editorial(script, draft['narration'], brief_fixture())
        script = script_fixture()
        words = script['scenes'][0]['narration'].split()
        script['scenes'][0]['narration'] = ' '.join(words[:4])
        script['scenes'][1]['narration'] = ' '.join(words[4:]) + ' ' + script['scenes'][1]['narration']
        with self.assertRaisesRegex(store.WorkflowError, 'ranh giới câu'):
            validate_editorial(script, draft['narration'], brief_fixture())

    def test_critic_rejects_incomplete_duplicate_or_inconsistent_checks(self):
        for mutate in (lambda c: c['checks'].pop(),
                       lambda c: c['checks'][0].update(rule='unknown'),
                       lambda c: c['checks'][0].update(rule='natural_flow'),
                       lambda c: c.update(naturalness_score=80),
                       lambda c: c.update(clarity_score=80),
                       lambda c: c.update(naturalness_score=101),
                       lambda c: c['checks'][0].update(passed=False)):
            draft = draft_fixture(); critique = critique_fixture(draft['narration']); mutate(critique)
            with self.assertRaises(store.WorkflowError):
                validate_critique(critique, draft, sources(), brief_fixture())
        ok = critique_fixture(draft_fixture()['narration'], naturalness=81, clarity=81)
        ok['checks'][1].update(passed=False, reason='Nhắc nhẹ')
        with self.assertRaises(store.WorkflowError):
            validate_critique(ok, draft_fixture(), sources(), brief_fixture())
        validate_critique(ok, draft_fixture(), sources(), brief_fixture(), raise_on_fail=False)

    def test_critic_revision_requires_a_second_judgment(self):
        draft = draft_fixture()
        with self.assertRaisesRegex(store.WorkflowError, 'Tự nhiên 75%, Dễ hiểu 85%'):
            validate_critique(critique_fixture(draft['narration'], False, naturalness=75, clarity=85),
                              draft, sources(), brief_fixture())
        validate_critique(critique_fixture(draft['narration'], True, naturalness=85, clarity=88),
                          draft, sources(), brief_fixture())

    def test_ui_explains_optional_endings(self):
        text = Path(__file__).with_name('web.js').read_text()
        self.assertIn('6. Câu chốt (tùy chọn):', text)
        self.assertIn('Dòng 5 và 6 tùy chọn độc lập', text)
        self.assertNotIn('Gồm đúng 6 dòng', text)
        self.assertNotIn('Twist bắt buộc', text)
        self.assertNotIn('6. Số hiện hình:', text)


class GuidelinePipeline(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(prefix='guideline-pipeline-')
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / 'video'
        env = patch.dict(os.environ, AI_BACKEND='codex', CODEX_MODEL=MODEL)
        env.start()
        self.addCleanup(env.stop)
        self.router = GuidelineRouter()
        self.patches = [patch('src.idea.generation.CLIENT_FACTORY', return_value=self.router),
                        patch('src.idea.research.search_wikipedia', return_value=[]),
                        patch('src.idea.research.fetch_html', side_effect=source_fetch)]
        for item in self.patches:
            item.start(); self.addCleanup(item.stop)
        create_project(self.project, 'Gấp giấy', brief=brief_fixture())

    def directory(self, state):
        return Path(state['generation']['path']).parent

    def test_three_phases_persist_evidence_review_and_approved_narration(self):
        state = run_workflow(self.project, ai=True)
        self.assertEqual(state['status'], 'awaiting_review')
        directory = self.directory(state)
        job = store.read_json(directory / 'job.json')
        self.assertEqual([call['phase'] for call in job['calls']], ['search', 'narration', 'critic', 'narration_revision_1', 'draft'])
        self.assertEqual(job['input']['guidelines_sha256'], rules.load_guidelines()[1])
        approved = store.read_json(directory / 'approved_narration.json')
        script = store.read_json(directory / 'script.json')['script']
        self.assertEqual(' '.join(scene['narration'] for scene in script['scenes']), approved['narration'])
        self.assertNotIn('global_visuals', script)
        self.assertTrue(all(scene['visual_intent'].strip() for scene in script['scenes']))
        exported = (directory / 'script.md').read_text()
        self.assertNotIn('## Khai báo toàn cục', exported)
        self.assertNotIn('#### 1. Kế thừa & thay đổi', exported)
        self.assertTrue(store.read_json(directory / 'critique.json')['all_passed'])
        self.assertEqual(store.read_json(directory / 'generation.json')['prompt_version'], PROMPT_VERSION)
        script_bundle = store.read_json(directory / 'script.json')
        self.assertEqual(script_bundle['judge']['naturalness_score'], 90)
        self.assertEqual(script_bundle['judge']['clarity_score'], 90)
        self.assertIn('Độ tự nhiên 90% · Độ dễ hiểu 90%', exported)
        judge_req = next(req for req in self.router.requests
                         if req.get('schema') and 'naturalness_score' in req['schema']['properties'])
        from src.shared.ai_config import model_settings
        self.assertEqual(judge_req['model'], model_settings()['judge_model'])
        self.assertEqual(judge_req['reasoning_effort'], model_settings()['judge_reasoning_effort'])
        web_text = Path(__file__).with_name('web.js').read_text()
        self.assertIn('Độ tự nhiên ', web_text)
        self.assertIn('Độ dễ hiểu ', web_text)
        run_workflow(self.project, ai=True)
        self.assertEqual(len(self.router.requests), 5)

    def test_resume_after_sol_uses_snapshot_and_never_repeats_calls(self):
        with patch('src.idea.generation.editing_messages', side_effect=store.WorkflowError('TEST_STOP', 'Pause')):
            with self.assertRaisesRegex(store.WorkflowError, 'TEST_STOP'):
                run_workflow(self.project, ai=True)
        self.assertEqual(len(self.router.requests), 4)
        with patch('src.idea.generation.load_guidelines', wraps=rules.load_guidelines):
            state = run_workflow(self.project, ai=True)
        self.assertEqual(state['status'], 'awaiting_review')
        self.assertEqual(len(self.router.requests), 5)
        self.assertEqual(self.router.preflights, 1)

    def test_visual_edits_preserve_globals_and_reject_incomplete_handoff_before_writing(self):
        from src.idea.service import edit_script
        state = run_workflow(self.project, ai=True)
        artifact = state['pending_reviews'][0]
        path = self.project / artifact['bundle']['script.json']['path']
        before = path.read_bytes()
        script = store.read_json(path)['script']
        scene = script['scenes'][0]
        with self.assertRaises(store.WorkflowError):
            edit_script(self.project, artifact['version'], scene_id=scene['scene_id'],
                        visual_intent='Chưa thể xác định hình ảnh.', expected_sha256=artifact['sha256'])
        self.assertEqual(path.read_bytes(), before)
        updated = 'Hiện tờ giấy gấp đôi dần ở giữa màn hình.'
        edit_script(self.project, artifact['version'], scene_id=scene['scene_id'],
                    visual_intent=updated, expected_sha256=artifact['sha256'])
        saved = store.read_json(path)['script']
        self.assertEqual(saved['scenes'][0]['visual_intent'], updated)

    def test_slicer_cannot_submit_missing_ending_visual_requirements(self):
        complete = self.router.complete
        def incomplete(payload):
            result = complete(payload)
            if not payload.get('search') and 'scenes' in payload['schema']['properties']:
                value = json.loads(result['choices'][0]['message']['content'])
                value['scenes'][-1]['visual_intent'] = 'Chỉ có hình minh họa.'
                result['choices'][0]['message']['content'] = json.dumps(value)
            return result
        self.router.complete = incomplete
        with self.assertRaises(store.WorkflowError):
            run_workflow(self.project, ai=True)
        self.assertFalse(get_status(self.project)['artifacts'])
        self.assertEqual(len(self.router.requests), 7)

    def test_new_guidelines_change_next_job_fingerprint(self):
        first = run_workflow(self.project, ai=True)
        old = store.read_json(self.directory(first) / 'job.json')['input']['guidelines_sha256']
        record_review(self.project, 'script', 'v001', 'request_changes', feedback='Giữ mạch kể')
        text = rules.load_guidelines()[0] + '\nQuy tắc bổ sung cho lượt mới.'
        with patch('src.idea.generation.load_guidelines', return_value=(text, rules.guideline_digest(text))):
            second = run_workflow(self.project, ai=True)
        new_job = store.read_json(self.directory(second) / 'job.json')
        self.assertNotEqual(new_job['input']['guidelines_sha256'], old)
        self.assertEqual((self.directory(second) / 'guidelines_snapshot.md').read_text(), text)

    def test_slicer_mutation_cannot_submit_even_after_repair_or_resume(self):
        complete = self.router.complete
        def mutate(payload):
            result = complete(payload)
            if not payload.get('search') and 'scenes' in payload['schema']['properties']:
                value = json.loads(result['choices'][0]['message']['content'])
                value['scenes'][1]['narration'] = value['scenes'][1]['narration'].replace('Nhưng', 'Rồi')
                result['choices'][0]['message']['content'] = json.dumps(value)
            return result
        self.router.complete = mutate
        for _ in range(2):
            with self.assertRaisesRegex(store.WorkflowError, 'từng ký tự'):
                run_workflow(self.project, ai=True)
            self.assertFalse(get_status(self.project)['artifacts'])
            self.assertEqual(len(self.router.requests), 7)

    def test_failed_judge_checks_inform_sol_and_do_not_block_submission(self):
        complete = self.router.complete
        rejected = []
        revised = draft_fixture()['narration'].replace(LINES[3], 'Cứ thế, độ dày tăng nhanh sau những lần gấp tiếp theo.')
        def reject_once(payload):
            result = complete(payload)
            if not payload.get('search'):
                props = payload['schema']['properties']
                if 'naturalness_score' in props and not rejected:
                    rejected.append(True)
                    result['choices'][0]['message']['content'] = json.dumps(
                        critique_fixture(None, False, naturalness=72, clarity=75,
                                         suggestions='Nối mượt câu 4 và giải thích rõ bước tăng dần.'),
                        ensure_ascii=False,
                    )
                elif 'narration' in props and 'judge_feedback' in payload['messages'][1]['content']:
                    value = json.loads(result['choices'][0]['message']['content'])
                    value['narration'] = revised
                    result['choices'][0]['message']['content'] = json.dumps(value, ensure_ascii=False)
            return result
        self.router.complete = reject_once
        state = run_workflow(self.project, ai=True)
        directory = self.directory(state)
        job = store.read_json(directory / 'job.json')
        self.assertEqual([call['phase'] for call in job['calls']],
                         ['search', 'narration', 'critic', 'narration_revision_1', 'draft'])
        self.assertNotEqual(store.read_json(directory / 'narration_draft.json')['narration'],
                            store.read_json(directory / 'approved_narration.json')['narration'])
        judge = store.read_json(directory / 'script.json')['judge']
        self.assertEqual(judge['applies_to'], 'initial_draft')
        self.assertFalse(judge['passed'])
        self.assertEqual(state['status'], 'awaiting_review')
        # Replay the entire pipeline from cached calls.
        from src.idea.generation import _produce
        _produce(Session(directory, job, self.router), 'Gấp giấy', brief_fixture())
        self.assertEqual(len(self.router.requests), 5)

    def test_revision_with_research_and_one_repair_uses_five_calls(self):
        run_workflow(self.project, ai=True)
        record_review(self.project, 'script', 'v001', 'request_changes', feedback='Thêm nguồn mới')
        self.router.needs_research = True
        complete = self.router.complete
        failed = []
        def break_once(payload):
            result = complete(payload)
            if not payload.get('search') and 'claims' in payload['schema']['properties'] and not failed:
                failed.append(True)
                result['choices'][0]['message']['content'] = '{bad json'
            return result
        self.router.complete = break_once
        state = run_workflow(self.project, ai=True)
        self.assertEqual(state['status'], 'awaiting_review')
        self.assertEqual(state['generation']['request_count'], 5)
        self.assertEqual(state['pending_reviews'][0]['version'], 'v002')

    def test_wikipedia_first_skips_llm_search_and_caps_narration_attempts_at_two(self):
        wiki = [dict(source_fetch('https://en.wikipedia.org/wiki/Paper_folding'),
                     source_id='source_01', discovery='wikipedia_api')]
        complete = self.router.complete
        judge_calls = [0]
        revised = draft_fixture()['narration'].replace(LINES[3], 'Cứ thế, độ dày tăng nhanh sau những lần gấp tiếp theo.')
        def cap_revisions(payload):
            result = complete(payload)
            if not payload.get('search'):
                props = payload['schema']['properties']
                if 'naturalness_score' in props:
                    judge_calls[0] += 1
                    result['choices'][0]['message']['content'] = json.dumps(
                        critique_fixture(None, True, naturalness=75, clarity=78,
                                         suggestions='Cần tự nhiên và dễ hiểu hơn.'),
                        ensure_ascii=False,
                    )
                elif 'narration' in props and 'judge_feedback' in payload['messages'][1]['content']:
                    value = json.loads(result['choices'][0]['message']['content'])
                    value['narration'] = revised
                    result['choices'][0]['message']['content'] = json.dumps(value, ensure_ascii=False)
            return result
        self.router.complete = cap_revisions
        with patch('src.idea.research.search_wikipedia', return_value=wiki):
            state = run_workflow(self.project, ai=True)
        directory = self.directory(state)
        job = store.read_json(directory / 'job.json')
        self.assertEqual([call['phase'] for call in job['calls']], [
            'narration', 'critic', 'narration_revision_1', 'draft'])
        self.assertEqual(job['calls'][2]['requested_model'], 'gpt-6.2-sol')
        self.assertEqual(len(self.router.requests), 4)
        self.assertEqual(judge_calls[0], 1)
        script_bundle = store.read_json(directory / 'script.json')
        self.assertEqual(script_bundle['judge']['applies_to'], 'initial_draft')
        self.assertEqual((script_bundle['judge']['naturalness_score'], script_bundle['judge']['clarity_score']), (75, 78))
        self.assertIn('Điểm bản nháp trước khi Sol sửa', (directory / 'script.md').read_text())



class TimingGuidelineRegressionTests(unittest.TestCase):
    def test_narration_rubric_contains_exactly_five_self_checks(self):
        text = rules.guidelines_for_phase(rules.load_guidelines()[0], 'narration')
        checklist = text.split('## PHẦN C')[1]
        self.assertEqual(len([line for line in checklist.splitlines() if line.startswith('- ')]), 5)

    def test_normal_scene_can_contain_four_sentences(self):
        script = script_fixture()
        first = script['scenes'][:4]
        merged = dict(first[0], narration=' '.join(scene['narration'] for scene in first))
        script['scenes'] = [merged] + script['scenes'][4:]
        for i, scene in enumerate(script['scenes'], 1):
            scene['scene_id'] = f's{i}'
        validate_editorial(script, brief=brief_fixture())


class AxioraShortsGuidelineTests(unittest.TestCase):
    def test_guidelines_and_prompts_enforce_axiora_shorts_rules(self):
        from src.idea.narration import NARRATION_SCHEMA, narration_messages

        raw_guidelines, _ = rules.load_guidelines()
        for header in ('## PHẦN A', '## PHẦN B', '## PHẦN C'):
            self.assertIn(header, raw_guidelines)
        narration_rubric = rules.guidelines_for_phase(raw_guidelines, 'narration')
        self.assertNotIn('## PHẦN B', narration_rubric)
        self.assertNotIn('[Pha 2]', narration_rubric)
        draft_rubric = rules.guidelines_for_phase(raw_guidelines, 'draft')
        self.assertNotIn('## PHẦN A', draft_rubric)
        self.assertNotIn('[Pha 1]', draft_rubric)
        self.assertIn('## PHẦN B', draft_rubric)

        self.assertEqual(len(CRITIQUE_RULES), 4)
        self.assertEqual(CRITIQUE_RULES, ('math_accuracy', 'natural_flow', 'hook_and_pacing', 'goal_alignment'))
        self.assertEqual(set(NARRATION_SCHEMA['properties']), {'title', 'main_idea', 'claims', 'narration'})

        brief = brief_fixture()
        draft = draft_fixture()
        for messages in (writing_messages('Đi dưới mưa', brief, sources()),
                         narration_messages('Đi dưới mưa', brief, sources()),
                         critic_messages('Đi dưới mưa', brief, draft)):
            prompt = messages[0]['content']
            self.assertIn('25–30 giây', prompt)
            self.assertIn('frame 0', prompt)
            self.assertIn('lựa chọn đối lập', prompt)
            self.assertIn('giây 0–3', prompt)
            self.assertIn('phản trực giác', prompt)
            self.assertIn('tác giả, năm', prompt)
            self.assertIn('giải thích cơ chế', prompt)
            self.assertIn('điều kiện áp dụng', prompt)

        critic_prompt = critic_messages('Đi dưới mưa', brief, draft)[0]['content']
        self.assertIn('không bắt buộc khớp nguyên văn', critic_prompt)
        self.assertIn('một từ', critic_prompt)
        self.assertIn('vòng lặp', critic_prompt)

        slicer_prompt = editing_messages('Đi dưới mưa', brief, sources(), draft)[0]['content']
        for phrase in ('frame 0', '3–7 từ', 'mô phỏng nhân–quả', 'thẻ nguồn', '2–3 giây',
                       'hai kết quả cạnh nhau', 'quay về gần bố cục mở đầu', 'KHÔNG bịa tọa độ'):
            self.assertIn(phrase, slicer_prompt)

    def test_twenty_five_seconds_duration_boundaries(self):
        from src.idea.service import duration_presets
        self.assertIn('25–35 giây', [item['value'] for item in duration_presets()])
        for duration in ('25–30 giây', '25–35 giây', '25–60 giây', '30–60 giây'):
            with self.subTest(duration=duration):
                _, brief = inputs(dict(topic='Đi dưới mưa', duration=duration))
                self.assertGreaterEqual(brief['min_seconds'], 25)
                self.assertLessEqual(brief['max_seconds'], 60)
        for minimum, maximum in ((24, 35), (25, 61), (25, 25), (35, 25)):
            with self.subTest(minimum=minimum, maximum=maximum):
                with self.assertRaisesRegex(Exception, '25–60'):
                    normalize_brief(dict(min_seconds=minimum, max_seconds=maximum))
        for rate in (0.4, 10.1):
            with self.assertRaisesRegex(Exception, 'Reading rate'):
                normalize_brief(dict(min_seconds=25, max_seconds=35, read_units_per_second=rate))

    def test_thirty_to_thirty_five_seconds_duration_and_presets(self):
        from src.idea.service import RECOMMENDED_SHORTS_DURATION, default_values, duration_presets

        with unittest.mock.patch('pathlib.Path.exists', return_value=False):
            self.assertEqual(default_values()['duration'], '25–30 giây')
        self.assertEqual(RECOMMENDED_SHORTS_DURATION, '25–30 giây')
        self.assertIn('30–35 giây', [item['value'] for item in duration_presets()])

        idea, raw_brief = inputs(dict(topic='Đi dưới mưa', goal=GOAL, duration='30–35 giây'))
        self.assertEqual(idea['duration'], '30–35 giây')
        brief = normalize_brief(raw_brief)
        self.assertEqual((brief['min_seconds'], brief['max_seconds']), (30, 35))
        self.assertEqual(narration_budget(brief), dict(min_units=75, max_units=164))

        script = script_fixture()
        duration = validate_script(script, sources(), brief)
        self.assertGreaterEqual(duration['whitespace_units'], 75)
        self.assertLessEqual(duration['whitespace_units'], 164)

    def test_markdown_exports_verified_urls_and_verification_notes(self):
        brief = inputs(dict(topic='Gấp giấy', goal=GOAL, duration='30–35 giây'))[1]
        script = script_fixture()
        srcs = sources()
        duration = validate_script(script, srcs, brief)

        verified_md = markdown(script, srcs, duration)
        self.assertIn('## Nguồn đã truy xuất', verified_md)
        self.assertIn('### Nguồn cho phần mô tả video', verified_md)
        self.assertIn('https://university.example/0', verified_md)
        self.assertIn('https://university.example/1', verified_md)
        self.assertIn('## Kiểm chứng & ghi chú nguồn', verified_md)
        self.assertIn('Đã xác minh', verified_md)
        self.assertNotIn('[CẦN KIỂM CHỨNG]', verified_md)

        unverified_script = copy.deepcopy(script)
        unverified_script['claims'][0]['statement'] = 'Khẳng định chưa đối chiếu [CẦN KIỂM CHỨNG]'
        unverified_script['claims'][0]['evidence'][0]['source_id'] = 'unverified_source'
        flagged_md = markdown(unverified_script, [], duration)
        self.assertIn('## Kiểm chứng & ghi chú nguồn', flagged_md)
        self.assertIn('[CẦN KIỂM CHỨNG]', flagged_md)

        failed_sources = copy.deepcopy(srcs)
        failed_sources[1]['status'] = 'failed'
        failed_md = markdown(script, failed_sources, duration)
        self.assertIn('## Kiểm chứng & ghi chú nguồn', failed_md)
        self.assertIn('[CẦN KIỂM CHỨNG]', failed_md)

    def test_optional_endings_remain_preserved_with_new_guidelines(self):
        base_lines = '\n'.join(GOAL.splitlines()[:4])
        body_lines = LINES[:7]
        cases = [
            ('', body_lines, 'Mô hình giữ nguyên và đứng ở kết quả.'),
            ('5. Câu hỏi: ' + QUESTION, body_lines + [QUESTION],
             'Hiện chữ: ' + QUESTION + ' Không hiển thị đáp án.'),
            ('6. Câu chốt: ' + CLOSING, body_lines + [CLOSING],
             'Mô hình tiếp tục xoay trong lúc đọc câu chốt.'),
            ('5. Câu hỏi: ' + QUESTION + '\n6. Câu chốt: ' + CLOSING,
             body_lines + [QUESTION, CLOSING],
             'Hiện chữ: ' + QUESTION + ' Không hiển thị đáp án. Mô hình tiếp tục xoay trong lúc đọc câu chốt.'),
        ]
        for ending, spoken_lines, last_visual in cases:
            with self.subTest(ending=ending):
                goal_text = base_lines + ('\n' + ending if ending else '')
                brief = inputs(dict(topic='Gấp giấy', goal=goal_text, duration='30–35 giây'))[1]
                narration = ' '.join(spoken_lines)
                draft = dict(title='Gấp giấy', main_idea='Tăng trưởng gấp đôi',
                             claims=script_fixture()['claims'], narration=narration)
                validate_narration(draft, sources(), brief)
                script = dict(title=draft['title'], main_idea=draft['main_idea'], claims=draft['claims'],
                              scenes=[dict(scene_id='s1', narration=' '.join(spoken_lines[:4]),
                                           visual_intent='Thiết lập khung hình từ frame 0.', claim_refs=['claim_01']),
                                      dict(scene_id='s2', narration=' '.join(spoken_lines[4:]),
                                           visual_intent=last_visual, claim_refs=['claim_01'])])
                validate_editorial(script, approved_narration=narration, brief=brief)

    def test_conversational_vietnamese_storytelling_guidance_in_prompts(self):
        from src.idea.narration import narration_messages

        brief = brief_fixture()
        draft = draft_fixture()
        for messages in (writing_messages('Monty Hall', brief, sources()),
                         narration_messages('Monty Hall', brief, sources()),
                         critic_messages('Monty Hall', brief, draft)):
            prompt = messages[0]['content']
            self.assertIn('Văn nói tự nhiên theo nhịp thở', prompt)
            self.assertIn('không áp giới hạn cứng số tiếng/câu', prompt)
            self.assertIn('user_idea', prompt)
            self.assertIn('CTA sáo rỗng kiểu AI', prompt)

        narration_prompt = narration_messages('Monty Hall', brief, sources())[0]['content']
        self.assertIn('trích dẫn tiếng Anh dài', narration_prompt)
        self.assertIn('Thế còn bạn', narration_prompt)
        self.assertIn('Bình luận nhé!', narration_prompt)


if __name__ == '__main__':
    unittest.main()
