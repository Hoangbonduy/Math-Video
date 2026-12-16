"""URL candidates still require independently fetched source content."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.idea.research import citations, collect_sources
from src.shared._workflow_store import WorkflowError


class ResearchURLTests(unittest.TestCase):
    def response(self, searched=False):
        return dict(model='test-model',
                    choices=[dict(finish_reason='stop', message=dict(content='Research candidates'))],
                    usage=dict(billing_source='codex_subscription'),
                    codex=dict(search_performed=searched, search_count=int(searched),
                               sources=[dict(url=f'https://example.org/{i}', title='Source', excerpt='Candidate')
                                        for i in range(2)]))

    def setUp(self):
        self.model = patch('src.shared.ai_utils.get_model', return_value='test-model')
        self.model.start()
        self.addCleanup(self.model.stop)

    def test_urls_without_search_are_candidates(self):
        found = citations(self.response())
        self.assertEqual(len(found), 2)
        self.assertTrue(all(s['discovery'] == 'codex_url_candidate' for s in found))

    def test_search_provenance_is_preserved(self):
        self.assertEqual(citations(self.response(True))[0]['discovery'], 'codex_search_candidate')

    def test_completed_trace_without_search_is_allowed(self):
        with TemporaryDirectory() as directory:
            response = self.response()
            response['codex'].update(trace_path=directory, session_id='session')
            events = [dict(type='thread.started', thread_id='session'), dict(type='turn.completed')]
            Path(directory, 'events.jsonl').write_text('\n'.join(json.dumps(e) for e in events))
            self.assertEqual(citations(response)[0]['discovery'], 'codex_url_candidate')
            events[0]['thread_id'] = 'other'
            Path(directory, 'events.jsonl').write_text('\n'.join(json.dumps(e) for e in events))
            with self.assertRaises(WorkflowError):
                citations(response)

    def test_url_candidates_must_be_fetched(self):
        fetched = []
        def fetch(url):
            fetched.append(url)
            text = 'Independent source content'
            return dict(url=url, text=text, status='success',
                        sha256=hashlib.sha256(text.encode()).hexdigest())
        with TemporaryDirectory() as directory:
            sources = collect_sources(Path(directory), self.response(), fetcher=fetch)
            self.assertEqual(len(fetched), 2)
            self.assertTrue(all(s['discovery'] == 'codex_url_candidate' for s in sources))

    def test_unreadable_urls_do_not_become_sources(self):
        def fail(url):
            raise WorkflowError('SOURCE_FETCH_FAILED', 'unreadable')
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(WorkflowError, 'RESEARCH_INSUFFICIENT'):
                collect_sources(Path(directory), self.response(), fetcher=fail)

    def test_response_text_accepts_explicit_override_model(self):
        from src.shared.ai_utils import response_text
        resp = dict(model='gpt-6.1-sol', choices=[dict(finish_reason='stop', message=dict(content='{"ok": true}'))])
        with self.assertRaisesRegex(WorkflowError, 'MODEL_MISMATCH'):
            response_text(resp)
        self.assertEqual(response_text(resp, expected_model='gpt-6.1-sol'), '{"ok": true}')

    def test_wikipedia_search_rejects_off_topic_extracts(self):
        from src.idea.research import search_wikipedia
        def fake_wiki(api_url, params, timeout):
            if params.get('list') == 'search':
                return dict(query=dict(search=[dict(title='Hoa Kỳ')]))
            return dict(query=dict(pages={'1': dict(
                title='Hoa Kỳ', fullurl='https://vi.wikipedia.org/wiki/Hoa_K%E1%BB%B3',
                extract='Hợp chúng quốc Hoa Kỳ là một quốc gia ở châu Mỹ với 50 tiểu bang và thủ đô Washington.' * 3,
            )}))
        with patch('src.idea.research._wiki_get_json', side_effect=fake_wiki):
            self.assertEqual(search_wikipedia('Tại sao ĐỔI CỬA lại thắng gấp đôi? (Nghịch lý 3 cánh cửa)'), [])


if __name__ == '__main__':
    unittest.main()
