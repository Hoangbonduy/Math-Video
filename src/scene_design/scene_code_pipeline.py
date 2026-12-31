"""Plan -> local references -> code -> render -> AI review -> human decision."""
import copy
import ast
import hashlib
from pathlib import Path
from src.shared import _workflow_store as store
from src.shared._workflow_store import WorkflowError
from src.shared import ai_config
from src.shared.ai_utils import redact
from src.scene_design import scene_contract as contract, scene_references, scene_theme, plan_validation
from src.scene_design import scene_pipeline as legacy, scene_vision, shorts, registry, scene_evidence
import json
from src.scene_design.scene_pipeline import _ask
from src.scene_design.design import CODE_SCHEMA, validate_code

VERSION=3
PLAN_SCHEMA=plan_validation.planner_schema()
MAX_REPAIRS=2


def _progress(session,phase,index):
    from src.shared.task_control import checkpoint
    checkpoint()
    session.job.update(progress=phase,design_pipeline=VERSION,repair_round=index,max_repairs=session.job.get('max_repairs',MAX_REPAIRS))
    session.save()


def validate_plan(plan,context):
    return plan_validation.validate(plan,context)


def _slim_script(script,has_handoff):
    if not isinstance(script,dict):
        return script
    out={}
    for k,v in script.items():
        if k=='claims' or (has_handoff and k=='global_visuals'):
            continue
        if k=='scenes':
            out['scenes']=[
                {sk:s[sk] for sk in ('scene_id','narration','visual_intent') if sk in s}
                for s in (v if isinstance(v,list) else [])
                if isinstance(s,dict)
            ]
        elif k in ('title','main_idea','global_visuals') or not isinstance(v,(dict,list)):
            out[k]=v
    return out


def _slim_capabilities(caps,minimal=False):
    if not isinstance(caps,dict):
        return caps
    if minimal:
        return {k:caps[k] for k in ('frame_contract','components','apis','imports') if k in caps}
    out=dict(caps)
    if isinstance(out.get('runtime'),dict):
        out['runtime']={k:v for k,v in out['runtime'].items() if k not in ('node','python','browser')}
    return out


def _slim_context(context,*,for_plan=False,repair_round=0):
    slim=dict(context)
    slim.pop('render_profile',None)
    if isinstance(slim.get('brief'),dict):
        slim['brief']={k:slim['brief'][k] for k in ('language','audience') if k in slim['brief']}
    if isinstance(slim.get('narration_timing'),dict):
        slim['narration_timing']={
            k:slim['narration_timing'][k]
            for k in ('audio_duration','scene_gap','target_seconds')
            if k in slim['narration_timing']
        }
    has_handoff=bool(slim.get('visual_handoff'))
    if 'script' in slim:
        slim['script']=_slim_script(slim['script'],has_handoff)
        if slim.get('video_mode') == 'long':
            sid = slim.get('scene', {}).get('scene_id')
            scenes = slim['script'].get('scenes', [])
            index = next((i for i, item in enumerate(scenes) if item['scene_id'] == sid), 0)
            slim['script']['scenes'] = [
                dict(scene_id=item['scene_id'], visual_intent=item.get('visual_intent', ''))
                for item in scenes[max(0, index - 1):index + 2]
            ]
    if 'system_capabilities' in slim:
        slim['system_capabilities']=_slim_capabilities(slim['system_capabilities'],minimal=(repair_round>0))
    if for_plan:
        for key in ('previous_scene_in_video','opening_scene_in_video'):
            if isinstance(slim.get(key),dict) and 'code' in slim[key]:
                slim[key]={k:v for k,v in slim[key].items() if k!='code'}
    if not for_plan and repair_round>0:
        for key in ('script','brief','previous_scene_in_video','opening_scene_in_video','selected_references'):
            slim.pop(key,None)
    return slim


def _mode_instruction(context, short, long):
    return long if context.get('video_mode') == 'long' else short


SHORTS_VISUAL_RULES = (
    'Keep important graphics at y=200..1050 centered near y=630, labels inside x=55..783. Reserve y>1152 for captions and UI. '
    'Opening scene only: make the contrast obvious on mute at frame 0. Start the action in frames 0..29, '
    'show a meaningful change or close-up in 30..59, then a surprising consequence in 60..89. '
    'Compress these beats for shorter openings. Never invent numbers or omit necessary conditions. '
    'A spring alone does not count as action. Omit opening titles, including legacy title hints in visual_intent. '
    'Never reserve title space. Retain meaningful labels, citations and closing questions. '
)

CHARACTER_CONTINUITY_RULES = (
    ' CHARACTER CONTINUITY: A recurring protagonist/listener is one immutable character across the entire video. '
    'Keep the same perceived person, gender presentation, face/skin, hairstyle or hat, outfit colors, and distinctive '
    'accessories in every scene. A diagram, close-up, headphones, or simplified icon must retain at least the same '
    'face plus two visible identity anchors. Never silently replace that character with a different person. '
)


def _plan(session,context,index,previous,issues):
    plan_context=_slim_context(dict(context,previous_visual_plan=previous,issues=issues),for_plan=True)
    instruction = _mode_instruction(context,
        'Plan one Axiora 2D Shorts Remotion scene from script/visual_intent. '
        'Preserve scene_id, narration, duration=target_seconds exactly; keep motion/reveals active through narration with consecutive timed beats (start/end milestones, no long hold). '
        '900x1600 logical canvas (exported 1080x1920, 30fps; coords in 900x1600); keep text/labels/citations in safe zone x=55..783, y=160..1152 (>=117px right, >=448px bottom). '
        'AXIORA RULES: '
        '(1) Frame-0 (Muc 3&8): If is_opening_scene, full subject/situation visible at frame 0 (opacity 1, no fade-in), HeroSpring 0.85->1.0 in frames 0..11. '
        + SHORTS_VISUAL_RULES +
        (shorts.PLAN if context.get("visual_profile") else
         '(3) Depth (Muc 5): StageBackground theme (math_logic, psychology_brain, everyday_physics), dotOpacity 0.14 (0.06/0 if dense), keep across scenes. ') +
        '(4) Focal (Muc 6): 2D vector style, fonts, layered depth/shadows; single subject ~45-65% width (405-585px); matching-scale comparisons, accent active detail only. '
        '(5) Pacing & Sim (Muc 10&11): Visual change every 45-75 frames after the hook; camera moves only to direct eyes; simulate cause-process-outcome in shared frame without fake numeric precision. '
        '(6) Citation (Muc 12): Verified study/model during mechanism explanation only (never premature/fabricated), CitationBadge (author, year, source) 60-90 frames in safe zone. '
        '(7) Answer & Loop (Muc 13&14): If concluding/is_closing_scene, side-by-side results in safe margins, highlight decisive difference, answer opening question+conditions, transition toward opening_scene_in_video to loop seamlessly. '
        'Continue from previous_scene_in_video (objects, groups, visual_strategy, palette, scale); never bounce to script agent. '
        + CHARACTER_CONTINUITY_RULES +
        'Observable criteria; beat times are approximate milestones (not exact speech sync). '
        'Declare semantic objects[].id and groups[].members (every member must exist in objects[].id), beats[].narration_excerpt (joined verbatim == narration), 1..16 APIs (StageBackground, HeroSpring, CitationBadge as needed) & valid recipe_ids; return best implementable construction (note uncertainty in visual_strategy). '
        'Return compact single-line JSON (no indentation or extra whitespace) matching the supplied schema.',
        'Plan one wide Remotion scene, logically 1600x900 at 30 fps. Preserve scene_id, exact narration and '
        'duration. Keep text in x=80..1520 y=45..765. Change visual action or framing every 10–15 seconds. '
        'Plan observable cause and effect, retain relevant palette and style, use the same scale when comparing, '
        'and avoid invented numbers. Return sparse beat milestones with excerpts that reconstruct the exact '
        'narration and declare tracked objects and groups. Refer to verified sources during the relevant beat.')
    if 'cast' in context:
        instruction=instruction.replace(', HeroSpring 0.85->1.0 in frames 0..11','')
        instruction+=' Use approved cast IDs. The rig draws all registered characters and props under the overlay. Plan their action, contact targets and state continuity explicitly.'
    schema = PLAN_SCHEMA
    if context.get('visual_profile'):
        schema = shorts.planner_schema(PLAN_SCHEMA)
    result=_ask(session,f'v3_plan_{index}',instruction,plan_context,schema)
    if context.get('visual_profile'):
        result = shorts.unpack(result, context, PLAN_SCHEMA)
    return plan_validation.prepare(result,context)


def validate_helper_calls(source,references):
    return source


def _code(session,context,plan,references,index,previous,issues):
    payload=dict(context,visual_plan=plan,previous_code=previous,issues=issues)
    history=payload.get('repair_history')
    if isinstance(history,list) and history and isinstance(history[-1],dict) and history[-1].get('issues')==issues:
        payload['repair_history']=history[:-1]
    if index==0:
        slim_refs=dict(references=references.get('references',[]) if isinstance(references,dict) else [])
        if isinstance(references,dict) and references.get('missing'):
            slim_refs['missing']=references['missing']
        payload['selected_references']=slim_refs
    else:
        payload['selected_references']=references
    code_context=_slim_context(payload,for_plan=False,repair_round=index)
    instruction = _mode_instruction(context,
        'Write runnable React TSX exporting GeneratedScene. Import only react, remotion, ./kit. '
        'Use useCurrentFrame, useVideoConfig (fps only; never size to output width/height), interpolate, spring. No registerRoot/Composition. '
        'Fixed 900x1600 CSS px canvas (absolute coords or SVG viewBox). '
        'Use ./kit (StageBackground, HeroSpring, CitationBadge, Text, Formula[tex], Panel) with id="..."; on custom SVG/HTML elements MUST use data-object-id="..." (NOT id="..."). '
        'Animate math/physics geometry in CSS/SVG from shared parameters; inline graphics only (no images, audio, video, URLs, CSS animations, timers, random, fs, net, env). '
        'SHORTS RULES: '
        'Keep ALL text/formulas/CitationBadge inside x=55..783, y=160..1152 (>=117px right, >=448px bottom); Vietnamese primary text >=56px, annotations >=26px. '
        'Use flex column with gap >=20 or non-overlapping bounds so text never overlaps/clips. '
        + (shorts.CODE if context.get("visual_profile") else
         '<StageBackground id="stage_bg" theme="math_logic"|"psychology_brain"|"everyday_physics" dotOpacity={0.14} /> (0.06/0 if dense). ') +
        'Frame-0 opacity: 1 (no fade-in); wrap hero in <HeroSpring id="hero"> (0.85->1.0 in 12 frames). '
        + SHORTS_VISUAL_RULES +
        'Single focal point (45-65% width or matching-scale panels, accent active detail, soft shadows); visual change every 45-75 frames after the hook; camera moves only to guide eyes; shared-frame simulation without fake precision. '
        'Render <CitationBadge author=... year=... source=... startFrame=... durationFrames={75} /> (60-90 frames) in safe zone when citing. '
        'If is_closing_scene, side-by-side conclusion/conditions in safe zone and loop transition toward opening_scene_in_video.code. '
        'Reuse previous_scene_in_video.code theme/palette/typography/styling/end state; keep plan milestones (estimates), geometry/labels distinct, and fixes in previous_code/issues/repair_history. '
        + CHARACTER_CONTINUITY_RULES +
        'Return compact single-line JSON with runnable source, requires_design_change=false, and reason="".',
        'Write runnable React TSX exporting the named GeneratedScene component. Import only react, remotion '
        'and ./kit. Use inline CSS or SVG and deterministic motion with useCurrentFrame. Use fixed 1600x900 '
        'logical coordinates and keep text inside x=80..1520 y=45..765. Track each meaningful element with '
        'data-object-id or the kit id prop. Follow the timed visual plan. Never request URLs, files, images, '
        'audio, video, timers, randomness or browser credentials. Return compact JSON matching the schema.')
    schema=CODE_SCHEMA
    if 'cast' in context:
        schema=registry.code_schema(schema)
        instruction=instruction.replace('wrap hero in <HeroSpring id="hero"> (0.85->1.0 in 12 frames).','')+registry.MOTION
    result=_ask(session,f'v3_code_{index}',instruction,code_context,schema)
    contract.structure(result,schema,'remotion_code')
    # Even a requested design change can carry a useful implementation: validate/run it.
    source=result['source']
    if context.get('visual_profile'):
        shorts.validate_art(source)
        source = source.removeprefix(shorts.MARKER)
        if context.get('is_opening_scene') and any(tag in source for tag in ('<HookTitle','opening_title','hook_title')):
            raise WorkflowError('INVALID_SCENE_CODE','Bỏ tiêu đề mở đầu và đưa hình lên cao.')
        source = (registry.pack(context,result) if 'cast' in context else shorts.MARKER)+source
    return validate_helper_calls(validate_code(source,context['assets']['assets']),references)


def _manifest(plan, render_profile=None):
    return dict(schema_version=VERSION,render_engine='remotion',scene_id=plan['scene_id'],narration=plan['narration'],
        purpose=plan['goal'],duration=plan['duration'],visual_strategy=plan['visual_strategy'],
        objects=plan['objects'],groups=plan['groups'],graphs=[],render_profile=render_profile or scene_theme.profile(),
        layout_plan=copy.deepcopy(plan))


def render_code(root,work,session,design,source,config):
    from src.scene_design import scene_generation as sg, scene_evidence, media_scene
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
        settings=dict(media_scene.profile(config['render']),target_duration=design['duration'],collect_layout=True)
        output=sg.RENDERER(root,design['scene_id'],version,code_path,'GeneratedScene',settings)
        if output['status']!='success':
            record.update(status='failed',error=output.get('error'));store.atomic_write(path,record)
            raise WorkflowError('RENDER_FAILED',output.get('error') or 'Remotion failed')
        report=store.read_json(Path(output['log_path']).with_suffix('.json'))
    ref=sg.render_reference(root,design['scene_id'],Path(report['video_path']),
        dict(clip_version=record['version'],code_path=record['code_path']))
    ref['video'].pop('layout_telemetry',None)
    wide = config['render'].get('frame_height') == 9
    canvas = 'LandscapeCanvas.tsx' if wide else 'Root.tsx'
    ref.update(preview_engine='direct_code',render_profile=media_scene.canvas_profile(wide),scene_id=design['scene_id'],
        job_id=session.job['job_id'],metadata_sha256=store.digest(root/ref['metadata_path']),
        plan_sha256=scene_evidence.fingerprint(design['layout_plan']),
        component_sha256=store.digest(Path(__file__).resolve().parents[2]/'remotion/src/kit.tsx'),
        canvas_sha256=store.digest(Path(__file__).resolve().parents[2]/'remotion/src'/canvas),
        theme_sha256=store.digest(Path(scene_theme.__file__)))
    if 'clip' in design:
        clip=design['clip']
        ref['keyframes']=sorted({round(k['at']*(ref['video']['frame_count']-1)) for t in clip['tracks'] for k in t['keys']})
        ref.update(shorts_library=registry.library_hash(),shorts_style=registry.STYLE,
                   cast_hash=scene_evidence.fingerprint(design['clip']['assets']))
    if source.startswith(shorts.MARKER):
        ref['shorts_library'] = shorts.library_hash()
        ref['shorts_style'] = shorts.STYLE
    store.atomic_write(path,dict(record,status='success',reference=ref))
    return ref


def evidence(root,work,ref,design,plan,*,frame_budget=180,extract_frames=True):
    from src.scene_design import scene_evidence
    metadata,binding=scene_evidence.verified_sources(root,ref,design,plan)
    frames,contact_sheets,spans,complete=scene_evidence.collect_frames(
        root,work,ref,metadata,frame_budget,extract_frames=extract_frames)
    checks,render_checks=scene_evidence.build_checks(ref,metadata,design,spans,complete)
    video=metadata['video']
    if design.get('visual_profile'):
        issues = shorts.audit_preview(store.project_path(root, ref['path']), video['fps'])
        if 'clip' in design:
            blockers=registry.audit(design['clip'],design.get('previous_end'),video.get('layout_telemetry',{}).get('rig',[]),video['frame_count'])
            checks['blocking']=blockers
            issues+=blockers
        checks['shorts_audit'] = issues
        checks['issues'].extend(issues)
        checks['passed'] = not checks['issues']
    # Duration mismatch is repair feedback, not grounds for hiding an existing video.
    if abs(video['duration_seconds']-design['duration'])>2/scene_theme.FPS+1e-6:
        checks['issues'].append(dict(category='timing',time=0,object_ids=[],
            problem=f"Video duration {video['duration_seconds']} differs from target {design['duration']}",
            fix='Adjust animation run_time budgets to the approved duration'))
        checks['passed']=False
    strategy=('Consecutive distinct encoded states, with first/last frames and identical holds compressed'
              if extract_frames else 'Frame extraction skipped (visual_review disabled)')
    if 'clip' in design:
        strategy='Key poses and distributed encoded samples, including first and last frames'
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
    blockers=store.read_json(work/'motion_checks.json').get('blocking',[])
    quality=dict(motion_checks_path=str((work/'motion_checks.json').relative_to(root)),
        blocking=blockers,passed=review['passed'] and not blockers,human_approval_required=True,pipeline_version=VERSION,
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
        render_engine='remotion',remotion_render=ref,design_pipeline=VERSION,quality_passed=quality['passed'],blocking=blockers,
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
    if context.get('visual_profile'):
        # A resumed repair reuses the visual plan, including the camera cues.
        for saved in sorted(directory.glob('round_*/design.json'), reverse=True):
            shots = store.read_json(saved).get('shot_plan')
            if shots:
                context['shot_plan'] = shots
                break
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
    if context.get('visual_profile'):
        capabilities = dict(capabilities, components=list(dict.fromkeys(
            capabilities['components'] + shorts.COMPONENTS)))
        capabilities['frame_contract']['themes'] = {'ivory': shorts.PROFILE}
        capabilities['apis'] = [a for a in capabilities['apis'] if a not in ('Img','staticFile','random')]
        for name in shorts.COMPONENTS:
            capabilities['component_apis'][name] = dict(available=True, module='./kit')
    legacy._write(cap_path,capabilities)
    if capabilities['runtime']['version']!=scene_references.remotion_runtime.info()['version']:
        raise WorkflowError('DEPENDENCY_ERROR','Installed Remotion changed during this job')
    assets=context.get('shared_assets') or dict(assets=[],failures=[],fallback_required=False)
    legacy._write(directory/'assets.json',assets)
    if context.get('visual_handoff'):legacy._write(directory/'visual_handoff.json',context['visual_handoff'])
    from src.scene_design.media_scene import canvas_profile
    wide = context.get('video_mode') == 'long'
    profile = canvas_profile(wide)
    if wide:
        capabilities = dict(capabilities, frame_contract=profile,
                            reference_rule='Use 1600x900 logical CSS coordinates and a named GeneratedScene.')
    context=dict(context,system_capabilities=capabilities,render_profile=profile,assets=assets)
    use_vision=(context.get('visual_review')
                if 'visual_review' in context and context.get('visual_review') is not None
                else ai_config.scene_visual_review_enabled())
    vision=None
    unavailable=None
    if use_vision:
        try:
            vision=scene_vision.CLIENT_FACTORY()
            if 'vision_pricing' not in job:
                job['vision_pricing']=vision.preflight(search=False)
        except WorkflowError as exc:
            if 'cast' not in context or exc.code in ('ARTIFACT_CHANGED','TASK_PAUSED','MODEL_MISMATCH'):
                raise
            unavailable=_detail(exc,'evaluating_frames')
            use_vision=False
        session.save()
        if use_vision and job['vision_pricing']['model']!=scene_vision.review_model():
            raise WorkflowError('MODEL_MISMATCH','Restore the configured visual review model')
    plan=None;source=None;issues=[];latest=None
    allowed={'INVALID_SCENE_DESIGN','INVALID_SCENE_REFERENCE','INVALID_SCENE_CODE','RENDER_FAILED',
             'SCENE_DURATION_MISMATCH','INVALID_MODEL_OUTPUT','INVALID_VISUAL_REVIEW'}
    for index in range(max_repairs+1):
        work=directory/f'round_{index:02}';work.mkdir(exist_ok=True)
        result_path=work/'result.json'
        if result_path.exists():
            result=store.read_json(result_path)
            if (work/'storyboard.json').exists():
                plan=store.read_json(work/'storyboard.json')
                if context.get('visual_profile'):
                    if (work/'design.json').exists():
                        context['shot_plan']=store.read_json(work/'design.json')['shot_plan']
                    else:
                        plan=None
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
            if context.get('visual_profile'):
                references['references'] = [dict(path='shorts/index.tsx', content=shorts.CODE)]
                for name, info in references['installed_apis'].items():
                    if name.split('.')[-1] in shorts.COMPONENTS:
                        info.update(available=True, module='./kit')
                references['missing'] = [api for api in references['missing']
                                         if api.split('.')[-1] not in shorts.COMPONENTS]
            legacy._write(work/'references.json',references)
            if references['missing']:
                raise WorkflowError('INVALID_SCENE_REFERENCE','Unavailable APIs: '+', '.join(references['missing']))
            design=_manifest(plan, context['render_profile']);design['generation_job_id']=job['job_id']
            if context.get('visual_profile'):
                design.update(visual_profile=shorts.PROFILE, character_registry=context.get('cast',context.get('character_registry')),
                              shot_plan=context['shot_plan'])
            if 'cast' not in context:
                legacy._write(work/'design.json',design)
            _progress(session,'writing_code' if index==0 else 'repairing_code',index)
            history=[dict(round=p.parent.name,issues=store.read_json(p)['issues'])
                     for p in sorted(directory.glob('round_*/result.json'))]
            source=_code(session,dict(context,repair_history=history),plan,references,index,source,issues)
            store.materialize(work,'scene.tsx',content=source.encode())
            _progress(session,'rendering_draft',index)
            if 'cast' in context:
                clip=json.loads(source.splitlines()[0].split(' ',2)[2])
                design.update(clip=clip,previous_video=context.get('previous_video'),previous_end=context.get('previous_end'),end_state=registry.boundary(clip,-1))
                legacy._write(work/'design.json',design)
            ref=render_code(root,work,session,design,source,context['config'])
            checks,render_checks,manifest=evidence(root,work,ref,design,plan,
                frame_budget=context.get('evidence_frame_budget',
                    max(180,ref['video']['frame_count'] + 1) if context.get('visual_profile') else 180),
                extract_frames=use_vision)
            scene_drafts.publish(root,work,session,ref)
            if latest is not None and latest[4].get('path') and latest[4].get('path')!=ref.get('path'):
                store.project_path(root,latest[4]['path']).unlink(missing_ok=True)
            if use_vision and not checks.get('blocking'):
                # A valid video remains reviewable even when Vision cannot return valid JSON.
                review=dict(passed=False,summary='AI chưa hoàn tất kiểm tra hình ảnh',criteria_results=[],issues=[])
                latest=(work,design,plan,assets,ref,review)
                _progress(session,'evaluating_frames',index)
                try:
                    review=legacy._review(root,session,vision,plan,design,manifest,render_checks,index,
                        phase_prefix='v3',visual_handoff=context.get('visual_handoff'),
                        visual_intent=context.get('scene',{}).get('visual_intent'))
                except WorkflowError as exc:
                    if 'clip' not in design or exc.code in ('ARTIFACT_CHANGED','TASK_PAUSED','MODEL_MISMATCH','INVALID_VISUAL_REVIEW'):
                        raise
                    review.update(summary='Chưa xác minh hình ảnh. Cần xem thủ công.',issues=[_detail(exc,'evaluating_frames')])
                    job.update(quality_issues=review['issues'])
                    session.save()
                    return _publish(root,directory,session,work,design,plan,assets,ref,review)
                # Exact duration is technical; other geometric measurements are visual review clues.
                timing=[i for i in checks['issues'] if (i['category']=='timing' and i['problem'].startswith('Video duration'))
                        or i in checks.get('shorts_audit', [])]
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
                if unavailable and not det_issues:
                    review=dict(passed=False,summary='AI chưa kiểm tra hình ảnh. Cần xem thủ công.',
                                criteria_results=[],issues=[unavailable])
                    job.update(quality_issues=review['issues'])
                    session.save()
                    return _publish(root,directory,session,work,design,plan,assets,ref,review)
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
    from src.scene_design import scene_generation as sg, media_scene
    root=Path(root)
    if artifact.get('origin') == 'media_template':
        return media_scene.render_final(root, artifact, config or sg._config(root))
    if artifact.get('origin') == 'editorial_template':
        from src.scene_design import editorial_scene
        return editorial_scene.render_final(root, artifact, config or sg._config(root))
    legacy.verify_quality(root,artifact)
    ref=artifact['remotion_render']
    if store.digest(root/ref['code_path'])!=ref['code_sha256']:
        raise WorkflowError('ARTIFACT_CHANGED','Approved source changed')
    design=store.read_json(root/artifact['path'])
    if ref.get('shorts_library') and ref['shorts_library'] != (registry.library_hash() if ref.get('shorts_style')==registry.STYLE else shorts.library_hash()):
        raise WorkflowError('ARTIFACT_CHANGED','Shorts 2.5D library changed after review')
    profile = ref.get('render_profile', {})
    canvas = 'LandscapeCanvas.tsx' if profile.get('logical_width') == 1600 else 'Root.tsx'
    for name,checksum in [('../../remotion/src/kit.tsx',ref.get('component_sha256')),
                          ('../../remotion/src/' + canvas,ref.get('canvas_sha256')),
                          ('scene_theme.py',ref.get('theme_sha256'))]:
        if checksum and store.digest(Path(__file__).parent/name)!=checksum:
            raise WorkflowError('ARTIFACT_CHANGED','Shared component/theme changed after scene review')
    runtime=scene_references.remotion_runtime.info()
    if runtime['version']!=ref['runtime']['version']:
        raise WorkflowError('DEPENDENCY_ERROR','Final render requires the reviewed Remotion runtime')
    # Keep the source and logical camera fixed; only increase pixel density.
    version=sg._clip_version(root,design['scene_id'])
    output=sg.RENDERER(root,design['scene_id'],version,ref['code_path'],'GeneratedScene',
        dict(media_scene.profile((config or sg._config(root))['render'],final=True),
              target_duration=design['duration'],collect_layout=True))
    if output['status']!='success':
        return output
    metadata_path=Path(output['log_path']).with_suffix('.json')
    metadata=store.read_json(metadata_path)
    preview=store.read_json(root/ref['metadata_path'])['video']['layout_telemetry']
    final=metadata['video'].get('layout_telemetry',{})
    checks=compare_layouts(preview,final,design)
    if 'clip' in design and (preview.get('rig')!=final.get('rig') or not final.get('rig')):
        checks['issues'].append(dict(problem='Chuyển động bản xuất khác bản xem trước.'))
        checks['passed']=False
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
    profile = design.get('render_profile') or scene_theme.profile()
    return dict(passed=not issues,issues=issues,compared_objects=checked,
        tolerance_scene_units=tolerance,preview_resolution=profile['preview_resolution'],
        final_resolution=profile['final_resolution'],frame_contract=profile)
