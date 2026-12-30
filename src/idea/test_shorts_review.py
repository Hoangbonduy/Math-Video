"""Offline Shorts regression checks, independent of project settings and media."""
import unittest
from unittest.mock import patch
from src.idea import narration, service
from src.preview import captions
from src.scene_design import media_scene


class ShortsReviewTests(unittest.TestCase):
    def test_review_checks(self):
        for failed in (*narration.JUDGE_CRITERIA, None):
            review = dict(naturalness_score=90, clarity_score=90,
                          checks=[dict(rule=r, passed=r != failed) for r in narration.JUDGE_CRITERIA])
            self.assertEqual(narration.critique_passed(review), failed is None)
            self.assertEqual(narration.critique_passed(review, long_form=True),
                             failed not in ('math_accuracy', 'goal_alignment'))
        review['clarity_score'] = 80
        self.assertFalse(narration.critique_passed(review))

    @patch('pathlib.Path.exists', return_value=False)
    def test_defaults(self, _):
        self.assertEqual(service.default_values()['duration'], '25–30 giây')
        self.assertEqual(service.default_values('long')['duration'], '480–720 giây')
        for duration in ('25–30 giây', '30–60 giây'):
            for ending in ('', '\n6. Câu chốt: Đăng ký Axiora nhé.'):
                _, brief = service.inputs(dict(topic='Hàng chờ', duration=duration,
                                                goal='1. Mở đầu: Bạn chọn hàng nào?' + ending))
                self.assertEqual(narration.extract_goal_info(brief)['has_line6'], bool(ending))

    def test_canvas(self):
        short = media_scene.canvas_profile()
        self.assertEqual(short['pacing_change_frames'], [45, 75])
        self.assertEqual(media_scene.canvas_profile(True)['pacing_change_frames'], [300, 450])
        for zone in short['shorts_safe_zone'].values():
            self.assertLess(zone['y_max'], zone['caption_range'][0])
        with patch('src.shared.ai_config.get_scene_model', return_value='offline'):
            from src.scene_design import scene_code_pipeline
        self.assertIn('60..89', scene_code_pipeline.SHORTS_VISUAL_RULES)

    def test_short_prompt(self):
        text, _ = narration.load_guidelines()
        _, brief = service.inputs(dict(topic='Hàng chờ', duration='25–30 giây'))
        prompt = narration.critic_messages('Hàng chờ', brief, {}, guidelines_text=text)[0]['content']
        for phrase in ('giây 0–3', 'giây 3–6', 'cả bốn checks', '25–30 giây'):
            self.assertIn(phrase, prompt)
        self.assertNotIn('giây 5–8', prompt)

    def test_caption_layout(self):
        metrics = captions.layout_metrics((1080, 1920))
        self.assertEqual(metrics['margin_v'], 356)
        self.assertEqual(captions.layout_metrics((1920, 1080), landscape=True)['margin_v'], 54)
        text = 'Bạn có chắc mình đang đứng ở hàng nhanh nhất trong ba hàng này không?'
        groups = captions.cues([dict(scene_id='s1', duration=4, audio_duration=4)], {'s1': text})
        self.assertEqual(' '.join(g['text'] for g in groups), text)
        self.assertTrue(all(len(g['text'].split()) <= 9 for g in groups))
