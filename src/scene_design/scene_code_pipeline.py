"""Plan -> local references -> code -> render -> AI review -> human decision."""
import copy
import ast
import hashlib
from pathlib import Path
from src.idea.content import parse_object
from src.shared import _workflow_store as store
from src.shared._workflow_store import WorkflowError
from src.shared import ai_config
from src.shared.ai_utils import response_text, redact
from src.scene_design import scene_contract as contract, scene_references, scene_theme, plan_validation
from src.scene_design import scene_pipeline as legacy, scene_vision
from src.scene_design.design import CODE_SCHEMA, validate_code

VERSION=3
PLAN_SCHEMA=plan_validation.planner_schema()
MAX_REPAIRS=2


def _progress(session,phase,index):
    from src.shared.task_control import checkpoint
    checkpoint()
    session.job.update(progress=phase,design_pipeline=VERSION,repair_round=index,max_repairs=session.job.get('max_repairs',MAX_REPAIRS))
    session.save()


def _ask(session,phase,instruction,context,schema):
    return parse_object(response_text(session.call(phase,legacy._messages(instruction,context),schema=schema)))


def validate_plan(plan,context):
    return plan_validation.validate(plan,context)


def _plan(session,context,index,previous,issues):
    plan_context=dict(context,previous_visual_plan=previous,issues=issues)
    for key in ('previous_scene_in_video','opening_scene_in_video'):
        if isinstance(plan_context.get(key),dict) and 'code' in plan_context[key]:
            plan_context[key]={k:v for k,v in plan_context[key].items() if k!='code'}
    result=_ask(session,f'v3_plan_{index}',
        'Plan one concrete Axiora 2D YouTube Shorts React/Remotion scene from the approved script and scene visual_intent. Preserve scene_id, '
        'narration and duration=target_seconds exactly. target_seconds comes from processed TTS audio plus a short scene gap. '
        'Keep explanatory movement/reveals active through the narration, with no long static final hold. Partition narration into consecutive timed beats with explicit start/end milestones. '
        'You own the concrete Remotion visual design (metaphors, layout, scale comparisons, colors, object IDs and beat timing) '
        'for a readable 900 x 1600 logical canvas (exported at 1080 x 1920, 30fps; always write coordinates in 900 x 1600); keep all text/labels/citations strictly inside the Shorts safe zone x=55..783, y=55..1250 '
        '(leaving >=117px logical / >=140px output right clearance for Shorts UI and >=350px logical / >=420px output bottom clearance for burned-in captions). '
        'AXIORA 2D SHORTS RULES: '
        '(1) Frame-0 storytelling (Muc 3 & 8): When is_opening_scene is true, show the complete main subject and situation immediately at frame 0 (mute-readable, opacity 1 from frame 0, no fade-in) with HeroSpring scaling 0.85->1.0 over the first 12 frames. '
        '(2) HookTitle (Muc 4): When is_opening_scene is true, plan a static 1-line HookTitle (3-7 short words, never repeating narration verbatim, #0B1120 text on #FACC15 pill, fontSize 56 logical, top 180 inside 150..267) visible ONLY frames 0..89 and hidden at frame 90 without shifting main visuals or bouncing. '
        '(3) Background depth (Muc 5): Choose StageBackground theme matching the topic (math_logic, psychology_brain, everyday_physics) with subtle dot grid (dotOpacity 0.14, lower 0.06 or 0 in dense scenes) and preserve it across scenes. '
        '(4) Single focal point (Muc 6): Maintain consistent 2D vector style, fonts, layered depth and soft shadows; single main subject occupies ~45-65% width (405-585px); in comparisons keep both sides matching-scale and accent ONLY the detail currently explained. '
        '(5) Pacing & Simulation (Muc 10 & 11): Introduce a meaningful visual change roughly every 75-90 frames (2.5-3.0s); move camera only when directing eyes to new info. Simulate cause, process and outcome in one shared coordinate frame/example without inventing fake numeric precision for qualitative illustrations. '
        '(6) Verified source citation (Muc 12): If the scene cites a verified study/model during mechanism explanation (never prematurely in hook, never fabricate unverified claims), plan a CitationBadge (author, year, source) shown 60-90 frames (2-3s) inside x=55..783, y=55..1250. '
        '(7) Answer & Loop return (Muc 13 & 14): When concluding or when is_closing_scene is true, place side-by-side results inside safe margins, highlight the decisive difference, answer the opening question with conditions if any, and transition layout back toward opening_scene_in_video for a seamless loop. '
        'If previous_scene_in_video is provided, maintain visual continuity directly from its actual objects, groups and visual_strategy '
        '(consistent palette, typography scale, shared IDs and ending state). Never ask to send work back to the script agent; '
        'adapt dense visual ideas into clean, readable motion. '
        'Describe what appears, moves and what viewers understand; give observable visual criteria. '
        'Beat times are approximate planning milestones for Remotion code, not verified speech timestamps. '
        'Do not create acceptance criteria requiring exact seconds/frames or synchronization with recorded narration. '
        'Timing review checks milestone presence and valid ordered bounds only. '
        'Declare semantic object IDs and groups. Choose 1..16 public installed APIs (including StageBackground, HookTitle, HeroSpring, CitationBadge where needed) and valid recipe_ids '
        'for reference lookup. Return the best implementable construction, noting uncertainty in the visual_strategy. '
        'Visual quality and geometry are judged on a rendered draft; uncertainty is not a reason to refuse a plan. '
        'Preserve approved content, material relationships and semantic reveal order. Use runtime capabilities. '
        'Return the supplied JSON schema only.',
        plan_context,PLAN_SCHEMA)
    return plan_validation.prepare(result,context)


def validate_helper_calls(source,references):
    return source


def _code(session,context,plan,references,index,previous,issues):
    result=_ask(session,f'v3_code_{index}',
        'Write a runnable React TSX module exporting GeneratedScene. Import only react, remotion and ./kit. '
        'Use useCurrentFrame, useVideoConfig, interpolate and spring for deterministic frame-based animation. '
        'The wrapper owns the Composition, duration, FPS and resolution; do not registerRoot or create a Composition. '
        'Scene content uses a fixed 900 x 1600 CSS pixel canvas at ALL output resolutions; use absolute positions or SVG viewBox. '
        'Do not size content using pixel output width or height from useVideoConfig. Use its fps for seconds to frames. '
        'Use StageBackground, HookTitle, HeroSpring, CitationBadge, Text, Formula (KaTeX tex prop), Panel from ./kit. Track semantic objects using id on kit components or data-object-id on SVG/HTML. '
        'Use CSS and SVG for animated mathematical/physical geometry, derive dependent objects from a shared parameter. '
        'SHORTS LAYOUT & MOTION RULES: '
        'Use readable Vietnamese text >=56 logical pixels for primary titles/labels (compact annotations/citations >=26), and keep ALL text, labels, formulas and CitationBadge inside Shorts safe margins x=55..783, y=55..1250 on the 900 x 1600 canvas (leaving >=117px right clearance and >=350px bottom clearance for captions). '
        'Use <StageBackground theme="math_logic" | "psychology_brain" | "everyday_physics" dotOpacity={0.14} /> (reduce dotOpacity to 0.06 or 0 in dense scenes). '
        'NEVER fade in main visuals from opacity 0 at frame 0: keep opacity: 1 from frame 0 and wrap the hero visual in <HeroSpring> (scales 0.85->1.0 in first 12 frames). '
        'For opening scenes (is_opening_scene=true), render the full situation at frame 0 and place a static single-line <HookTitle top={180}> (3-7 words, #0B1120 on #FACC15, fontSize 56) which auto-hides at frame >= 90 without spring/bounce or shifting main visuals. '
        'Keep one focal point (45-65% width for single subject, or matching-scale comparison panels with accent color only on active detail, subtle layering/shadows). '
        'Trigger a meaningful visual change every 75-90 frames; move camera only to guide eyes to new info. Simulate cause-process-outcome in one shared coordinate frame without fake numeric precision when qualitative. '
        'When citing a verified source during mechanism explanation, render <CitationBadge author=... year=... source=... startFrame=... durationFrames={75} /> (60-90 frames) inside x=55..783, y=55..1250. '
        'For closing scenes (is_closing_scene=true), show side-by-side conclusion and conditions inside safe margins, and transition the final composition back toward opening_scene_in_video (reuse opening_scene_in_video.code layout/anchors if provided) for a seamless loop. '
        'Keep geometry and labels distinct, preserve approved narration, first/end states, relationships and semantic reveal order. '
        'Use storyboard start/end milestones to guide animation; they are estimates and do not require exact speech synchronization. '
        'Use only inline graphics; no images, audio, video, external URLs, CSS animations, timers, random values, filesystem, network or environment access. '
        'Use the supplied installed APIs and references. If previous_scene_in_video.code is present, reuse its visual language '
        '(theme, palette, typography, shared styling and ending state) for seamless continuity across scenes. '
        'Keep all earlier fixes from previous_code/issues/repair_history. '
        'Return the supplied JSON schema with runnable source and requires_design_change=false.',
        dict(context,visual_plan=plan,selected_references=references,previous_code=previous,issues=issues),CODE_SCHEMA)
    contract.structure(result,CODE_SCHEMA,'remotion_code')
    # Even a requested design change can carry a useful implementation: validate/run it.
    source=result['source']
    return validate_helper_calls(validate_code(source,context['assets']['assets']),references)


def _manifest(plan):
    return dict(schema_version=VERSION,render_engine='remotion',scene_id=plan['scene_id'],narration=plan['narration'],
        purpose=plan['goal'],duration=plan['duration'],visual_strategy=plan['visual_strategy'],
        objects=plan['objects'],groups=plan['groups'],graphs=[],render_profile=scene_theme.profile(),
        layout_plan=copy.deepcopy(plan))


def render_code(root,work,session,design,source,config):
    from src.scene_design import scene_generation as sg, scene_evidence
    checksum=hashlib.sha256(source.encode()).hexdigest()
    path=work/'code_render.json'
    record=store.read_json(path) if path.exists() else None
    if record and record['source_sha256']!=checksum:
        raise WorkflowError('CACHE_CORRUPT','Saved scene source changed')
    if record and record['status']=='success':
        ref=record['reference']
        scene_evidence.verified_sources(root,ref,design,design['layout_plan'])
        return ref
    metadata=root/f"logs/{design['scene_id']}_{record['version']}.json" if record else None
    report=store.read_json(metadata) if metadata and metadata.exists() else {}
    if report.get('status')=='failed':
        raise WorkflowError('RENDER_FAILED',report.get('error') or 'Saved render failed')
    if report.get('status')!='success':
        version=sg._clip_version(root,design['scene_id'])
        code_path=f"scenes/{design['scene_id']}_{version}.tsx"
        store.materialize(root,code_path,content=source.encode())
        record=dict(status='running',version=version,code_path=code_path,source_sha256=checksum)
        store.atomic_write(path,record)
        settings=dict(scene_theme.render_profile(config['render']),target_duration=design['duration'],collect_layout=True)
        output=sg.RENDERER(root,design['scene_id'],version,code_path,'GeneratedScene',settings)
        if output['status']!='success':
            record.update(status='failed',error=output.get('error'));store.atomic_write(path,record)
            raise WorkflowError('RENDER_FAILED',output.get('error') or 'Remotion failed')
        report=store.read_json(Path(output['log_path']).with_suffix('.json'))
    ref=sg.render_reference(root,design['scene_id'],Path(report['video_path']),
        dict(clip_version=record['version'],code_path=record['code_path']))
    ref['video'].pop('layout_telemetry',None)
    ref.update(preview_engine='direct_code',render_profile=scene_theme.profile(),scene_id=design['scene_id'],
        job_id=session.job['job_id'],metadata_sha256=store.digest(root/ref['metadata_path']),
        plan_sha256=scene_evidence.fingerprint(design['layout_plan']),
        component_sha256=store.digest(Path(__file__).resolve().parents[2]/'remotion/src/kit.tsx'),
        canvas_sha256=store.digest(Path(__file__).resolve().parents[2]/'remotion/src/Root.tsx'),
        theme_sha256=store.digest(Path(scene_theme.__file__)))
    store.atomic_write(path,dict(record,status='success',reference=ref))
    return ref


def evidence(root,work,ref,design,plan,*,frame_budget=180,extract_frames=True):
    from src.scene_design import scene_evidence
    metadata,binding=scene_evidence.verified_sources(root,ref,design,plan)
    frames,contact_sheets,spans,complete=scene_evidence.collect_frames(
        root,work,ref,metadata,frame_budget,extract_frames=extract_frames)
    checks,render_checks=scene_evidence.build_checks(ref,metadata,design,spans,complete)
    video=metadata['video']
    # Duration mismatch is repair feedback, not grounds for hiding an existing video.
    if abs(video['duration_seconds']-design['duration'])>2/scene_theme.FPS+1e-6:
        checks['issues'].append(dict(category='timing',time=0,object_ids=[],
            problem=f"Video duration {video['duration_seconds']} differs from target {design['duration']}",
            fix='Adjust animation run_time budgets to the approved duration'))
        checks['passed']=False
    strategy=('Consecutive distinct encoded states, with first/last frames and identical holds compressed'
              if extract_frames else 'Frame extraction skipped (visual_review disabled)')
    manifest=dict(frames=frames,contact_sheets=contact_sheets,
        video_sha256=ref['sha256'],scene_id=design['scene_id'],render_version=ref['version'],
        encoded_visual_states=spans,source_kind='preview',
        sampling=dict(limit=frame_budget,review_frame_count=len(frames),complete=complete,
            strategy=strategy))
    for name,value in [('layout_telemetry.json',video.get('layout_telemetry',{})),
                       ('motion_checks.json',checks),('render_checks.json',render_checks)]:
        store.atomic_write(work/name,value)
    scene_evidence.seal(root,work,manifest,binding,render_checks)
    store.atomic_write(work/'evidence.json',manifest)
    return checks,render_checks,manifest


def _publish(root,directory,session,work,design,plan,assets,ref,review):
    from src.scene_design import scene_generation as sg, scene_drafts
    scene_drafts.verify(root,store.read_json(store.project_path(root,session.job['draft']['path'])))
    sg._design_files(directory,design,assets,dict(schema_version=VERSION,datasets=[]))
    for name,value in [('assets.json',assets),('storyboard.json',plan),('remotion_render.json',ref)]:
        legacy._write(directory/name,value)
    paths=[p for p in directory.rglob('*') if p.is_file() and p.suffix in ('.json','.png','.jpg','.tsx')
           and p.name not in ('job.json','quality.json')]
    paths += [root/ref[k] for k in ('path','code_path','log_path','metadata_path')]
    quality=dict(passed=review['passed'],human_approval_required=True,pipeline_version=VERSION,
        design_sha256=store.digest(directory/'design.json'),video_sha256=ref['sha256'],
        storyboard_sha256=store.digest(directory/'storyboard.json'),
        review_model=(session.job.get('vision_pricing') or {}).get('model','dom_only'),summary=review['summary'],
        repairs=session.job.get('repair_round',0),max_repairs=MAX_REPAIRS,issues=review['issues'],
        evidence_files=[dict(path=str(p.relative_to(root)),sha256=store.digest(p)) for p in paths])
    legacy._write(directory/'quality.json',quality)
    for render_file in sorted(directory.glob('round_*/code_render.json')):
        try:
            record=store.read_json(render_file)
        except (OSError,ValueError,WorkflowError):
            continue
        other_path=(record.get('reference') or {}).get('path') if isinstance(record,dict) else None
        if isinstance(other_path,str) and other_path.endswith('.mp4') and other_path!=ref.get('path'):
            try:
                store.project_path(root,other_path).unlink(missing_ok=True)
            except (OSError,WorkflowError):
                pass
    session.job.update(progress='ready_for_review',quality_issues=review['issues']);session.save()
    return directory/'design.json',dict(review_path=str((directory/'design.md').relative_to(root)),
        render_engine='remotion',remotion_render=ref,design_pipeline=VERSION,quality_passed=review['passed'],
        quality_path=str((directory/'quality.json').relative_to(root)),
        storyboard_path=str((directory/'storyboard.json').relative_to(root)))


def _detail(exc,phase):
    return dict(code=exc.code,category='meaning' if phase=='planning_visuals' else 'relation',
        owner='vision_reviewer' if phase=='evaluating_frames' else 'planner' if phase=='planning_visuals' else 'code_generator',
        time=0,object_ids=[],problem=redact(str(exc)),
        fix='Inspect the saved draft and repair the implementation using this feedback')


def generate(root,directory,session,context):
    from src.scene_design.script_visuals import with_visual_handoff
    from src.scene_design import scene_drafts
    context=with_visual_handoff(context)
    job=session.job
    session.max_requests=12
    max_repairs=job.get('input',{}).get('max_repairs',MAX_REPAIRS)
    if type(max_repairs) is not int or not 0<=max_repairs<=MAX_REPAIRS:
        raise WorkflowError('INVALID_INPUT','At most two automatic repairs are allowed')
    job['max_repairs']=max_repairs
    if (directory/'quality.json').exists():
        quality=legacy.verify_quality(root,dict(sha256=store.digest(directory/'design.json'),
            quality_path=str((directory/'quality.json').relative_to(root)),
            remotion_render=store.read_json(directory/'remotion_render.json')))
        return directory/'design.json',dict(review_path=str((directory/'design.md').relative_to(root)),
            render_engine='remotion',remotion_render=store.read_json(directory/'remotion_render.json'),
            design_pipeline=VERSION,quality_passed=quality['passed'],
            quality_path=str((directory/'quality.json').relative_to(root)),
            storyboard_path=str((directory/'storyboard.json').relative_to(root)))
    cap_path=directory/'system_capabilities.json'
    capabilities=store.read_json(cap_path) if cap_path.exists() else scene_references.capabilities()
    legacy._write(cap_path,capabilities)
    if capabilities['runtime']['version']!=scene_references.remotion_runtime.info()['version']:
        raise WorkflowError('DEPENDENCY_ERROR','Installed Remotion changed during this job')
    assets=context.get('shared_assets') or dict(assets=[],failures=[],fallback_required=False)
    legacy._write(directory/'assets.json',assets)
    if context.get('visual_handoff'):legacy._write(directory/'visual_handoff.json',context['visual_handoff'])
    context=dict(context,system_capabilities=capabilities,render_profile=scene_theme.profile(),assets=assets)
    use_vision=(context.get('visual_review')
                if 'visual_review' in context and context.get('visual_review') is not None
                else ai_config.scene_visual_review_enabled())
    vision=None
    if use_vision:
        vision=scene_vision.CLIENT_FACTORY()
        if 'vision_pricing' not in job:
            job['vision_pricing']=vision.preflight(search=False);session.save()
        if job['vision_pricing']['model']!=scene_vision.review_model():
            raise WorkflowError('MODEL_MISMATCH','Restore the configured visual review model')
    plan=None;source=None;issues=[];latest=None
    allowed={'INVALID_SCENE_DESIGN','INVALID_SCENE_REFERENCE','INVALID_SCENE_CODE','RENDER_FAILED',
             'SCENE_DURATION_MISMATCH','INVALID_MODEL_OUTPUT','INVALID_VISUAL_REVIEW'}
    for index in range(max_repairs+1):
        work=directory/f'round_{index:02}';work.mkdir(exist_ok=True)
        result_path=work/'result.json'
        if result_path.exists():
            result=store.read_json(result_path)
            if (work/'storyboard.json').exists():plan=store.read_json(work/'storyboard.json')
            if (work/'scene.tsx').exists():source=(work/'scene.tsx').read_text()
            issues=result['issues']
            if result.get('reference') and result.get('review'):
                latest=(work,store.read_json(work/'design.json'),plan,assets,result['reference'],result['review'])
            if result.get('passed') and latest:
                return _publish(root,directory,session,*latest)
            continue
        ref=None;review=None
        try:
            if plan is None:
                _progress(session,'planning_visuals',index)
                plan=_plan(session,context,index,plan,issues)
            legacy._write(work/'storyboard.json',plan)
            _progress(session,'reading_references',index)
            references=scene_references.lookup(plan['required_apis'],plan['recipe_ids'])
            legacy._write(work/'references.json',references)
            if references['missing']:
                raise WorkflowError('INVALID_SCENE_REFERENCE','Unavailable APIs: '+', '.join(references['missing']))
            design=_manifest(plan);design['generation_job_id']=job['job_id']
            legacy._write(work/'design.json',design)
            _progress(session,'writing_code' if index==0 else 'repairing_code',index)
            history=[dict(round=p.parent.name,issues=store.read_json(p)['issues'])
                     for p in sorted(directory.glob('round_*/result.json'))]
            source=_code(session,dict(context,repair_history=history),plan,references,index,source,issues)
            store.materialize(work,'scene.tsx',content=source.encode())
            _progress(session,'rendering_draft',index)
            ref=render_code(root,work,session,design,source,context['config'])
            checks,render_checks,manifest=evidence(root,work,ref,design,plan,
                frame_budget=context.get('evidence_frame_budget',180),
                extract_frames=use_vision)
            scene_drafts.publish(root,work,session,ref)
            if latest is not None and latest[4].get('path') and latest[4].get('path')!=ref.get('path'):
                store.project_path(root,latest[4]['path']).unlink(missing_ok=True)
            if use_vision:
                # A valid video remains reviewable even when Vision cannot return valid JSON.
                review=dict(passed=False,summary='AI chưa hoàn tất kiểm tra hình ảnh',criteria_results=[],issues=[])
                latest=(work,design,plan,assets,ref,review)
                _progress(session,'evaluating_frames',index)
                review=legacy._review(root,session,vision,plan,design,manifest,render_checks,index,
                    phase_prefix='v3',visual_handoff=context.get('visual_handoff'),
                    visual_intent=context.get('scene',{}).get('visual_intent'))
                # Exact duration is technical; other geometric measurements are visual review clues.
                timing=[i for i in checks['issues'] if i['category']=='timing' and i['problem'].startswith('Video duration')]
                review=copy.deepcopy(review)
                review['issues']=timing+review['issues']
                review['passed']=review['passed'] and not timing
                legacy._write(work/'visual_review.json',review)
                issues=review['issues']
                latest=(work,design,plan,assets,ref,review)
                job['draft']['review']=dict(passed=review['passed'],summary=review['summary'],
                    criteria_passed=sum(r['passed'] for r in review['criteria_results']),
                    criteria_total=len(review['criteria_results']),vision_status='completed')
            else:
                det_issues=list(checks['issues'])
                if not checks.get('passed',True) and not det_issues:
                    det_issues.append(dict(category='layout',time=0,object_ids=[],
                        problem='Kiểm tra bố cục/kỹ thuật không đạt nhưng thiếu chi tiết lỗi.',
                        fix='Kiểm tra lại bố cục DOM và thời lượng video.'))
                if not det_issues:
                    review=dict(passed=True,
                        summary='Đã qua kiểm tra kỹ thuật và bố cục DOM; chờ người dùng duyệt preview.',
                        criteria_results=[],issues=[])
                else:
                    review=dict(passed=False,
                        summary='Phát hiện lỗi kỹ thuật/bố cục DOM; đang tự động sửa mã.',
                        criteria_results=[],issues=det_issues)
                issues=review['issues']
                latest=(work,design,plan,assets,ref,review)
                job['draft']['review']=dict(passed=review['passed'],summary=review['summary'],
                    criteria_passed=0,criteria_total=0,vision_status='skipped')
            session.save()
            legacy._write(result_path,dict(passed=review['passed'],issues=issues,reference=ref,review=review))
            if review['passed']:return _publish(root,directory,session,*latest)
        except WorkflowError as exc:
            if exc.code not in allowed:raise
            phase=job.get('progress')
            issues=[_detail(exc,phase)]
            # If reference selection failed, the next repair revises the handoff.
            if phase in ('planning_visuals','reading_references'):
                issues[0]['category']='unsupported' if phase=='reading_references' else 'meaning'
                issues[0]['fix']='Correct required_apis / recipe_ids or return a usable scene plan'
                plan=None
            if latest and ref:
                review=dict(latest[-1],passed=False,issues=issues)
                latest=(*latest[:-1],review)
                job['draft']['review']=dict(passed=False,summary='AI chưa hoàn tất kiểm tra; xem lỗi còn lại',
                    vision_status='failed',criteria_passed=0,criteria_total=0)
                session.save()
            legacy._write(result_path,dict(passed=False,issues=issues,
                **(dict(reference=ref,review=review) if ref and latest else {})))
    job.update(quality_issues=issues);session.save()
    if latest:
        work,design,plan,assets,ref,review=latest
        remaining=list(review['issues'])
        for item in issues:
            if item not in remaining:remaining.append(item)
        review=dict(review,passed=False,issues=remaining,
                    summary='Đã dừng sau tối đa 2 lượt sửa. Xem bản nháp và lỗi còn lại để quyết định.')
        return _publish(root,directory,session,work,design,plan,assets,ref,review)
    job.update(progress='quality_failed');session.save()
    raise WorkflowError('SCENE_QUALITY_FAILED','No playable draft after two repairs. '+'; '.join(i['problem'] for i in issues)[:1200])


def render_final(root, artifact, config=None):
    """Rerender approved source at native final resolution without model calls."""
    from src.scene_design import scene_generation as sg
    root=Path(root)
    legacy.verify_quality(root,artifact)
    ref=artifact['remotion_render']
    if store.digest(root/ref['code_path'])!=ref['code_sha256']:
        raise WorkflowError('ARTIFACT_CHANGED','Approved source changed')
    design=store.read_json(root/artifact['path'])
    for name,checksum in [('../../remotion/src/kit.tsx',ref.get('component_sha256')),
                          ('../../remotion/src/Root.tsx',ref.get('canvas_sha256')),
                          ('scene_theme.py',ref.get('theme_sha256'))]:
        if checksum and store.digest(Path(__file__).parent/name)!=checksum:
            raise WorkflowError('ARTIFACT_CHANGED','Shared component/theme changed after scene review')
    runtime=scene_references.remotion_runtime.info()
    if runtime['version']!=ref['runtime']['version']:
        raise WorkflowError('DEPENDENCY_ERROR','Final render requires the reviewed Remotion runtime')
    # Keep the source and logical camera fixed; only increase pixel density.
    version=sg._clip_version(root,design['scene_id'])
    output=sg.RENDERER(root,design['scene_id'],version,ref['code_path'],'GeneratedScene',
        dict(scene_theme.render_profile((config or sg._config(root))['render'],final=True),
              target_duration=design['duration'],collect_layout=True))
    if output['status']!='success':
        return output
    metadata_path=Path(output['log_path']).with_suffix('.json')
    metadata=store.read_json(metadata_path)
    preview=store.read_json(root/ref['metadata_path'])['video']['layout_telemetry']
    final=metadata['video'].get('layout_telemetry',{})
    checks=compare_layouts(preview,final,design)
    path=metadata_path.with_suffix('.layout.json');store.atomic_write(path,checks)
    output['layout_checks_path']=str(path)
    if not checks['passed']:
        output.update(status='failed',error='FINAL_LAYOUT_MISMATCH: '+str(checks['issues'])[:1000])
    return output


def compare_layouts(preview,final,design,tolerance=.03):
    # Preserve the reviewed geometry; existing visual warnings belong to human review.
    issues=[]
    known={o['id'] for o in design['objects']} & set(preview.get('object_ids',[]))
    if not final.get('checked_frames') or not known<=set(final.get('object_ids',[])):
        issues.append(dict(problem='Final layout telemetry is incomplete'))
    expected={row['frame']:row for row in preview.get('samples',[])}
    actual={row['frame']:row for row in final.get('samples',[])}
    checked=0
    for frame,a in expected.items():
        b=actual.get(frame)
        if not b:
            issues.append(dict(frame=frame,problem='Final render is missing a preview layout milestone'))
            continue
        for oid in known:
            x,y=a['objects'].get(oid),b['objects'].get(oid)
            if x is None and y is None:
                continue
            if x is None or y is None or any(abs(v-w)>tolerance for v,w in zip(x['box'],y['box'])):
                issues.append(dict(frame=frame,object_ids=[oid],problem='Final geometry differs from reviewed preview'))
            checked+=1
    return dict(passed=not issues,issues=issues,compared_objects=checked,
        tolerance_scene_units=tolerance,preview_resolution=[360,640],final_resolution=[1080,1920],
        frame_contract=scene_theme.profile())
