import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.scene_design import scene_references
from src.shared import workflow
from src.shared._workflow_store import WorkflowError
from src.shared.review import record_review


class FirstSceneScopeTests(unittest.TestCase):
    def test_workflow_dispatches_selected_scene(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workflow.create_project(root, 'Example')
            script = root / 'script.md'
            script.write_text('Example narration')
            workflow.submit_artifact(root, 'script', 'v001', script, scene_ids=['s1', 's2'])
            record_review(root, 'script', 'v001', 'approve')
            with patch('src.scene_design.scene_generation.run_scenes', return_value={'ok': True}) as generate:
                self.assertEqual(workflow.run_workflow(root, ai=True), {'ok': True})
                self.assertEqual(generate.call_args.kwargs['scene_id'], 's1')
                self.assertEqual(workflow.run_workflow(root, ai=True, scene_id='s2'), {'ok': True})
                self.assertEqual(generate.call_args.kwargs['scene_id'], 's2')
                with self.assertRaises(WorkflowError):
                    workflow.run_workflow(root, ai=True, scene_id='missing')
                self.assertEqual(workflow.run_workflow(root, ai=True, scene_id='s1', auto_continue=True), {'ok': True})
                self.assertTrue(generate.call_args.kwargs['auto_continue'])
                self.assertEqual(generate.call_count, 3)

    def test_lookup_reads_requested_api_from_local_remotion_reference(self):
        def inspect(names):
            return {name: {'available': True, 'module': 'remotion'} for name in names}
        with patch.object(scene_references, '_inspect', side_effect=inspect):
            result = scene_references.lookup(['interpolate'], [])
        paths = [item['path'] for item in result['references']]
        self.assertTrue(any(path == 'remotion/INDEX.md' for path in paths))
        self.assertTrue(all(item['content'] for item in result['references']))

    def test_previous_scene_context_loads_real_code_for_s2_and_skips_s1(self):
        import json
        from src.scene_design import scene_generation as sg, scene_vision
        from src.scene_design.script_visuals import with_visual_handoff
        from src.shared import _workflow_store as store

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workflow.create_project(root, 'Continuity')
            script = root / 'script.md'
            script.write_text('Narr 1. Narr 2.')
            workflow.submit_artifact(root, 'script', 'v001', script, scene_ids=['s1', 's2'])
            record_review(root, 'script', 'v001', 'approve')

            (root / 'scenes').mkdir(exist_ok=True)
            code_path = root / 'scenes' / 's1_v001.tsx'
            code_path.write_text('export const GeneratedScene = () => null;', encoding='utf-8')
            s1_design = root / 's1_design.json'
            store.atomic_write(s1_design, dict(
                scene_id='s1', narration='Narr 1.', visual_strategy='Number line from 0 to 10.',
                objects=[dict(id='axis', kind='shape')], groups=[]))
            workflow.submit_artifact(root, 'scene_design', 'v001', s1_design, scene_id='s1')
            with store.locked_project(root) as locked:
                project, reviews = workflow._load(locked)
                art = workflow._latest(project, 'scene_design', 's1')
                # Unapproved failed s1 must NOT be inherited by s2.
                art.update(quality_passed=False, remotion_render=dict(code_path='scenes/s1_v001.tsx'))
                workflow._save(locked, project, reviews)
                self.assertEqual(sg._previous_scene_context(locked, project, reviews, 's2'), (None, None))
                failed_drafts = dict(s1=dict(status='failed', design_path='s1_design.json',
                                             review=dict(passed=False),
                                             reference=dict(code_path='scenes/s1_v001.tsx')))
                self.assertEqual(sg._previous_scene_context(locked, project, reviews, 's2', failed_drafts), (None, None))

                # Once s1 passes quality (or is approved), s2 inherits its real state and code.
                art.update(quality_passed=True)
                workflow._save(locked, project, reviews)
                self.assertEqual(sg._previous_scene_context(locked, project, reviews, 's1'), (None, None))
                snap, sha = sg._previous_scene_context(locked, project, reviews, 's2')
                self.assertEqual(snap['scene_id'], 's1')
                self.assertEqual(snap['visual_strategy'], 'Number line from 0 to 10.')
                self.assertEqual(snap['objects'], [dict(id='axis', kind='shape')])
                self.assertEqual(snap['code'], 'export const GeneratedScene = () => null;')
                self.assertTrue(sha)

            ctx = with_visual_handoff(dict(script=dict(scenes=[dict(scene_id='s1')]), scene=dict(scene_id='s1')))
            self.assertNotIn('visual_handoff', ctx)

            vision_msgs = scene_vision.messages(
                root, dict(beats=[]), dict(schema_version=2),
                dict(frames=[], contact_sheets=[], sampling=dict(complete=True)),
                dict(), visual_intent='Hiện câu hỏi cuối, không hiển thị đáp án.')
            vision_payload = json.loads(vision_msgs[1]['content'][0]['text'])
            self.assertEqual(vision_payload['visual_intent'], 'Hiện câu hỏi cuối, không hiển thị đáp án.')
            self.assertNotIn('visual_handoff', vision_payload)


if __name__ == '__main__':
    unittest.main()


def test_auto_sequence_registers_all_scenes_in_order_without_intermediate_approval(tmp_path):
    from src.shared import _workflow_store as store
    from src.scene_design import scene_generation as sg
    from tests.ai_support import FakeCodex
    workflow.create_project(tmp_path, 'Sequence')
    source=tmp_path/'script.md';source.write_text('One. Two. Three.')
    ids=['s1','s2','s3']
    workflow.submit_artifact(tmp_path,'script','v001',source,scene_ids=ids)
    record_review(tmp_path,'script','v001','approve')
    project,_=workflow._load(tmp_path)
    script=dict(workflow._latest(project,'script',None),bundle={})
    payload=dict(script=dict(scenes=[dict(scene_id=sid,narration=sid+'.') for sid in ids]),brief={})
    order=[]
    def design(root,directory,session,context):
        sid=context['scene']['scene_id'];order.append(sid)
        path=directory/'design.json'
        store.atomic_write(path,dict(scene_id=sid,narration=sid+'.',duration=2))
        store.atomic_write(directory/'assets.json',dict(assets=[]))
        video=directory/'preview.mp4';video.write_bytes(b'fixture video')
        return path, dict(remotion_render=dict(path=str(video.relative_to(root)),sha256=store.digest(video),
            code_path=str(path.relative_to(root)),log_path=str(path.relative_to(root)),
            metadata_path=str(path.relative_to(root)),version='v001'))
    with patch.object(sg,'_context',return_value=(script,payload,dict.fromkeys(ids))), \
         patch.object(workflow,'_verify_script_approval',return_value='same'), \
         patch('src.idea.visuals.require_visual_readiness'), \
         patch('src.scene_design.remotion_runtime.info'), \
         patch('src.preview.video_export.prepare_scene_audio',return_value=dict(target_seconds=2)), \
         patch.object(sg,'CLIENT_FACTORY',return_value=FakeCodex()), \
         patch.object(sg,'_design',side_effect=design), \
         patch.object(workflow,'get_status',return_value={}):
        sg.run_scenes(tmp_path,auto_continue=True)
        assert order==ids
        # Pending designs are retained on a subsequent continue request.
        sg.run_scenes(tmp_path,auto_continue=True)
        assert order==ids
        current,_=workflow._load(tmp_path)
        missing=workflow._latest(current,'scene_design','s2')['remotion_render']['path']
        (tmp_path/missing).unlink()
        sg.run_scenes(tmp_path,auto_continue=True)
        assert order==ids+['s2']
    project,reviews=workflow._load(tmp_path)
    assert project['stage']=='scene_design'
    assert all(workflow._request(reviews,workflow._latest(project,'scene_design',sid))['status']=='pending' for sid in ids)
