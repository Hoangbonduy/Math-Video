"""Loopback-only review UI. Mutation requires matching Origin, token and request ID."""
import concurrent.futures
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import secrets
import threading
from urllib.parse import urlsplit,parse_qs,quote

from src.shared import workflow as wf
from src.shared import _workflow_store as store
from src.shared._workflow_store import WorkflowError
from src.shared.review import record_review
from src.scene_design import scene_revision as rev, registry
from src.shared.env import load_local_env

API_VERSION = 1


class ReviewServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,project_dir,port=8765):
        load_local_env()
        from src.shared.ai_config import scene_trial_enabled
        self.scene_trial=scene_trial_enabled()
        self.root=Path(project_dir).resolve()
        if not self.root.exists() or not any(self.root.iterdir()):
            wf.create_project(self.root, 'Video mới')
            from src.idea.service import save_draft, default_values
            save_draft(self.root, default_values())
        wf.get_status(self.root)
        self.token=secrets.token_urlsafe(32); self.jobs={}; self.jobs_lock=threading.RLock(); self.task_controls={}
        self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
        from src.shared.codex_auth import CodexAuth
        self.codex_auth=CodexAuth()
        super().__init__(('127.0.0.1',port),Handler)
        self.origin=f'http://127.0.0.1:{self.server_port}'
        self.launcher_url=None
        self.project_launcher=None

    def projects_url(self):
        with self.jobs_lock:
            if not self.launcher_url:
                from src.shared.project_launcher import ProjectLauncher
                launcher=ProjectLauncher(0, self.root.parent)
                thread=threading.Thread(target=launcher.serve_forever,daemon=True)
                thread.start()
                self.project_launcher=(launcher,thread)
                self.launcher_url=launcher.origin
            return self.launcher_url

    def enqueue(self,key,callback):
        with self.jobs_lock:
            if self.codex_auth.busy:
                raise WorkflowError('CODEX_AUTH_BUSY','Hoàn tất hoặc hủy đăng nhập Codex trước khi chạy tác vụ.')
            if key in self.jobs and self.jobs[key]['state'] in ('queued','working','pausing'): return
            from src.shared.task_control import TaskControl
            control=TaskControl(); self.task_controls[key]=control
            self.jobs[key]=dict(state='queued',error=None)
        def work():
            with self.jobs_lock: self.jobs[key]['state']='working'
            try:
                from src.shared.task_control import task_scope
                with task_scope(control):
                    control.check()
                    callback()
                    control.check()
                with self.jobs_lock: self.jobs[key]['state']='done'
            except Exception as exc:
                from src.shared.ai_utils import redact
                paused=isinstance(exc,WorkflowError) and exc.code=='TASK_PAUSED'
                with self.jobs_lock: self.jobs[key]=dict(state='paused' if paused else 'failed',error=None if paused else redact(str(exc)))
        self.pool.submit(work)

    def pause_scene(self,scene_id):
        state=wf.get_status(self.root)
        if scene_id not in state['scene_ids']:
            raise WorkflowError('SCENE_NOT_FOUND','Không có cảnh này.')
        with self.jobs_lock:
            keys=['generate:'+scene_id,'preview:'+scene_id]
            if any(j['scene_id']==scene_id and j['status'] in ('planned','working') for j in state.get('scene_generation',{}).get('jobs',[])):
                keys.append('workflow')
            selected=[key for key in keys if self.jobs.get(key,{}).get('state') in ('queued','working','pausing')]
            if not selected:
                if any(self.jobs.get(key,{}).get('state')=='paused' for key in keys):return
                raise WorkflowError('TASK_NOT_RUNNING','Cảnh không có tác vụ đang chạy. Tải lại trang để xem kết quả.')
            for key in selected:
                self.jobs[key]['state']='pausing'
                self.task_controls[key].pause()
        with store.locked_project(self.root) as root:
            project,reviews=wf._load(root)
            script=wf._latest(project,'script',None)
            project.setdefault('scene_pauses',{})[scene_id]=dict(script_sha256=script['sha256'])
            wf._save(root,project,reviews)

    def continue_scenes(self, scene_id=None, retry_uncertain=None, attempt_id=None, *, evidence_frame_budget=None):
        state=wf.get_status(self.root)
        stage=state['stage']
        sequence=stage=='scene_design' and scene_id is None and not attempt_id and evidence_frame_budget is None
        if stage in ('scene_design','scene_clip'):
            if not state['scene_ids'] or (scene_id is not None and scene_id not in state['scene_ids']):
                raise WorkflowError('SCENE_NOT_FOUND', 'Scene not found in this project.')
            scene_id=scene_id or state['scene_ids'][0]
        key='workflow' if sequence or not scene_id else 'generate:'+scene_id
        self.enqueue(key,lambda:wf.run_workflow(
            self.root,ai=True,scene_id=scene_id,retry_uncertain=retry_uncertain,
            scene_trial=self.scene_trial,attempt_id=attempt_id,auto_continue=sequence,
            **(dict(evidence_frame_budget=evidence_frame_budget) if evidence_frame_budget is not None else {})))

    def recover(self):
        from src.scene_design.scene_drafts import recover_rendered
        recover_rendered(self.root)
        state=wf.get_status(self.root)
        if state['stage']=='script' and state.get('generation',{}).get('status') in ('working','planned'):
            self.enqueue('workflow',lambda:wf.run_workflow(self.root,ai=True))

    def server_close(self):
        if self.project_launcher:
            launcher,thread=self.project_launcher
            launcher.shutdown()
            launcher.server_close()
            thread.join()
            self.project_launcher=None
        self.codex_auth.close()
        super().server_close(); self.pool.shutdown(wait=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def _host(self): return self.headers.get('Host')==self.server.origin.removeprefix('http://')
    def send_json(self,status,data):
        payload=json.dumps(data,ensure_ascii=False).encode(); self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store'); self.end_headers()
        try: self.wfile.write(payload)
        except (BrokenPipeError,ConnectionResetError): pass
    def _headers(self,kind,size,status=200):
        self.send_response(status); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(size))
        self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self'; frame-ancestors 'none'")
    def do_GET(self):
        if not self._host(): self.send_json(403,dict(error='Invalid host')); return
        url=urlsplit(self.path)
        if url.path=='/projects':
            self.send_response(303)
            self.send_header('Location',self.server.projects_url())
            self.send_header('Content-Length','0')
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            return
        if url.path=='/api/scene-activity':
            if self.headers.get('X-Review-Token')!=self.server.token:
                self.send_json(403,dict(error='Invalid local review session')); return
            from src.scene_design.scene_activity import snapshot
            query=parse_qs(url.query)
            try:
                result=snapshot(self.server.root,query.get('scene_id',[''])[0],query.get('job_id',[''])[0])
                self.send_json(200,result)
            except (WorkflowError,OSError,ValueError,KeyError) as exc:
                self.send_json(404,dict(error=str(exc)))
            return
        if url.path=='/api/codex-auth':
            if self.headers.get('X-Review-Token')!=self.server.token:
                self.send_json(403,dict(error='Invalid local review session')); return
            self.send_json(200,self.server.codex_auth.snapshot(force=True)); return
        if url.path=='/api/state':
            state=wf.get_status(self.server.root)
            from src.idea.service import default_values
            from src.idea.visuals import project_visual_readiness
            state['idea_defaults']=default_values(state['video_mode'])
            state['scene_trial_mode']=self.server.scene_trial
            from src.scene_design.scene_drafts import current, failed_renders
            state['scene_drafts']=current(self.server.root)
            state['scene_render_evidence']=failed_renders(self.server.root)
            state['script_visual_readiness']=project_visual_readiness(self.server.root,state)
            from src.scene_design.scene_replay import available
            state['saved_design_scenes']=available(self.server.root)
            from src.preview.video_export import status as export_status
            state['video_export']=export_status(self.server.root)
            state['continuous_preview']={}
            state['music']={}
            with self.server.jobs_lock: tasks=dict(self.server.jobs)
            from src.shared.ai_config import get_model, model_settings
            self.send_json(200,dict(project=state,token=self.server.token,tasks=tasks,api_version=API_VERSION,codex_auth=self.server.codex_auth.snapshot(),ai_provider=dict(backend=state['ai_backend'],**model_settings()),capabilities=['script_history','new_generation','remotion_design','continuous_preview','scene_design_v2','codex_auth','ai_provider','scene_pause'])); return
        if url.path=='/api/script-history':
            from src.script_history.service import history, detail
            try:
                version=parse_qs(url.query).get('version',[None])[0]
                result=detail(self.server.root,version) if version else history(self.server.root)
                self.send_json(200,result)
            except WorkflowError as exc:
                self.send_json(404 if exc.code=='SCRIPT_NOT_FOUND' else 409,dict(error=str(exc)))
            return
        if url.path=='/api/remotion-runtime':
            from src.scene_design.remotion_runtime import info
            try: self.send_json(200,info())
            except WorkflowError as exc: self.send_json(200,dict(available=False,error=str(exc)))
            return
        if url.path=='/api/context':
            self.send_json(200,self._context()); return
        if url.path=='/music-media':
            from src.preview.music import resolve
            try: target=resolve(parse_qs(url.query).get('id',[''])[0])
            except WorkflowError as exc: self.send_json(403,dict(error=str(exc))); return
            self._file(target); return
        if url.path=='/media':
            path=parse_qs(url.query).get('path',[''])[0]
            try: target=self._media(path)
            except WorkflowError as exc: self.send_json(403,dict(error=str(exc))); return
            self._file(target); return
        web=Path(__file__).with_name('review_web')
        files={'/':web/'index.html','/app.js':web/'app.js','/style.css':web/'style.css'}
        files['/motion.mjs']=registry.ENGINE/'motion.mjs'
        files['/cast.css']=web/'cast.css'
        files['/cast.js']=web/'cast.js'
        for feature in ('idea','scene_design','preview','script_history'):
            files['/'+feature+'/web.js']=Path(__file__).resolve().parents[1]/feature/'web.js'
        if url.path not in files: self.send_json(404,dict(error='Not found')); return
        self._file(files[url.path])
    def _context(self):
        """Read registered content for the editor without opening arbitrary JSON files."""
        state=wf.get_status(self.server.root)
        def read(path):
            try:
                if Path(path).is_absolute(): path=str(Path(path).relative_to(self.server.root))
                target=store.project_path(self.server.root,path)
                if target.suffix!='.json' or target.is_symlink() or target.stat().st_size>2_000_000: return {}
                value=json.loads(target.read_text(encoding='utf-8'))
                return value if isinstance(value,dict) else {}
            except (WorkflowError,OSError,ValueError): return {}
        script=next((a for a in reversed(state['artifacts']) if a['stage']=='script' and not a.get('invalidated')),{})
        content=read(script.get('bundle',{}).get('script.json',{}).get('path',''))
        research=read(script.get('bundle',{}).get('research.json',{}).get('path',''))
        designs={}; config=read('scene_config.json')
        artifacts=[a for a in state['artifacts'] if a['stage']=='scene_design' and not a.get('invalidated')]
        for revision in state['scene_revisions']:
            if revision['status']!='cancelled': artifacts.extend(revision['designs'].values())
        for artifact in artifacts:
            design=read(artifact.get('path',''))
            if design: designs[artifact['scene_id']+':'+artifact['version']]=design
            for name,component in artifact.get('bundle',{}).items():
                if name=='scene_config.json': config=read(component['path'])
        with store.locked_project(self.server.root) as root:
            project,_=wf._load(root)
            cast=registry.get(root,project)
        return dict(cast=cast,script=content.get('script',{}),brief=state.get('brief') or content.get('brief',{}),
                    sources=research.get('sources',[]), scene_media=content.get('scene_media',{}),
                    duration_estimate=content.get('duration_estimate',{}),
                    judge=content.get('judge') or script.get('judge') or {},
                    designs=designs,
                    render=config.get('render',{}))
    def _media(self,path):
        target=store.project_path(self.server.root,path)
        if target.suffix.lower() not in ('.png','.jpg','.jpeg','.mp4','.md','.wav','.mp3','.srt','.json','.py','.tsx','.log'): raise WorkflowError('MEDIA_DENIED','Not review media')
        state=wf.get_status(self.server.root); allowed=set()
        from src.preview.video_export import media_files as export_media_files
        allowed.update(export_media_files(self.server.root))
        artifacts=list(state['artifacts'])
        artifacts.extend(state.get('design_previews',{}).values())
        from src.scene_design.scene_drafts import media_files
        allowed.update(media_files(self.server.root))
        for r in state['scene_revisions']:
            artifacts.extend(r['designs'].values()); artifacts.extend(r['clips'].values())
        for a in artifacts:
            for name in ('path','review_path','preview_path','audio_path','narration_path','subtitle_path','code_path','log_path','metadata_path','quality_path','storyboard_path'):
                if a.get(name):
                    p=Path(a[name]); allowed.add(p.resolve() if p.is_absolute() else (self.server.root/p).resolve())
            allowed.update((self.server.root/c['path']).resolve() for name,c in a.get('bundle',{}).items() if name=='script.json' or a.get('design_pipeline') in (2,3) and name.endswith(('quality.json','storyboard.json','evidence.json','visual_review.json','render_checks.json','motion_checks.json','result.json')) or Path(c['path']).suffix not in ('.json',))
            if a.get('manifest_path'): allowed.add((self.server.root/a['manifest_path']).resolve())
        if target.is_symlink() or target.resolve() not in allowed or not target.is_file(): raise WorkflowError('MEDIA_DENIED','Not registered review media')
        return target
    def _file(self,path):
        size=path.stat().st_size; start,end=0,size-1; status=200
        value=self.headers.get('Range')
        if value:
            import re
            match=re.fullmatch(r'bytes=(\d*)-(\d*)',value)
            if not match or not size: self.send_json(416,dict(error='Invalid range')); return
            a,b=match.groups()
            if not a and b: start=max(0,size-int(b))
            elif a: start=int(a); end=min(size-1,int(b)) if b else size-1
            else: self.send_json(416,dict(error='Invalid range')); return
            if start>end or start>=size: self.send_json(416,dict(error='Range outside media')); return
            status=206
        self._headers(mimetypes.guess_type(path)[0] or 'application/octet-stream',end-start+1,status)
        self.send_header('Accept-Ranges','bytes')
        if status==206: self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.end_headers()
        try:
            with path.open('rb') as f:
                f.seek(start); left=end-start+1
                while left:
                    data=f.read(min(left,65536))
                    if not data: break
                    self.wfile.write(data); left-=len(data)
        except (BrokenPipeError,ConnectionResetError): pass
    def do_POST(self):
        if not self._host() or self.headers.get('Origin')!=self.server.origin or self.headers.get('X-Review-Token')!=self.server.token:
            self.send_json(403,dict(error='Invalid local review session')); return
        try:
            length=int(self.headers.get('Content-Length',0))
            if not 0<length<=20000: raise WorkflowError('INVALID_INPUT','Request size limit')
            data=json.loads(self.rfile.read(length))
            request_id=data.get('request_id')
            if not isinstance(request_id,str) or not 1<=len(request_id)<=100: raise WorkflowError('INVALID_INPUT','Request ID is required')
            if self.path=='/api/ai-models':
                with self.server.jobs_lock:
                    if any(t['state'] in ('queued','working','pausing') for t in self.server.jobs.values()) or self.server.codex_auth.busy:
                        raise WorkflowError('JOB_BUSY','Chờ tác vụ hoàn tất trước khi đổi model.')
                    from src.shared.ai_config import set_model_settings
                    result=set_model_settings(data.get('settings'))
                self.send_json(200,result); return
            if self.path=='/api/ai-provider':
                with self.server.jobs_lock:
                    if any(t['state'] in ('queued','working','pausing') for t in self.server.jobs.values()) or self.server.codex_auth.busy:
                        raise WorkflowError('JOB_BUSY','Chờ tác vụ hoặc phiên đăng nhập hoàn tất trước khi đổi nguồn AI.')
                    from src.shared.ai_config import set_backend
                    result=set_backend(data.get('backend'))
                self.send_json(200,result); return
            if self.path in ('/api/codex-login','/api/codex-logout','/api/codex-login-cancel'):
                with self.server.jobs_lock:
                    if any(t['state'] in ('queued','working','pausing') for t in self.server.jobs.values()):
                        raise WorkflowError('JOB_BUSY','Chờ tác vụ hiện tại hoàn tất trước khi đổi tài khoản Codex.')
                    if self.path=='/api/codex-login-cancel':
                        result=self.server.codex_auth.cancel()
                    else:
                        result=self.server.codex_auth.start(request_id,method=data.get('method','device'),logout=self.path=='/api/codex-logout')
                self.send_json(200,result); return
            if self.server.codex_auth.busy and self.path!='/api/idea-draft':
                raise WorkflowError('CODEX_AUTH_BUSY','Hoàn tất hoặc hủy đăng nhập Codex trước khi chạy tác vụ.')
            if self.path=='/api/cast':
                op=data.get('op')
                if op=='generate':
                    self.server.enqueue('cast',lambda:registry.generate(self.server.root,data))
                elif op in ('edit','restore','lock','approve'):
                    from src.shared.job_session import _job_lock
                    with _job_lock(self.server.root):
                        registry.update(self.server.root,data,op)
                    if op=='approve':
                        self.server.continue_scenes()
                else:
                    raise WorkflowError('INVALID_INPUT','Tác vụ mẫu không hợp lệ.')
                self.send_json(200,dict(ok=True)); return
            allowed={'/api/idea-draft','/api/script-edit','/api/start','/api/feedback','/api/approve','/api/continue','/api/script-delete','/api/design-preview','/api/render-saved','/api/pause-scene','/api/failed-scene-feedback','/api/export-video','/api/export-video-no-music','/api/export-voice-sample','/api/scene-media','/api/import-world-model','/api/render-world-model-offline'}
            if self.path not in allowed or data.get('revision_id'):
                raise WorkflowError('NOT_AVAILABLE','Chức năng này chưa được kết nối trong bản v2.')
            if self.path in ('/api/feedback','/api/approve') and data.get('stage') not in ('script','scene_design','scene_clip'):
                raise WorkflowError('NOT_AVAILABLE','Chức năng này chưa được kết nối trong bản v2.')
            if self.path=='/api/feedback' and data.get('stage')=='scene_clip':
                raise WorkflowError('NOT_AVAILABLE','Chỉnh sửa clip chưa được kết nối trong bản v2.')
            # record_review validates scope, checksums and stage in its transaction.
            # Approval needs no full status view before or after that transaction.
            state=wf.get_status(self.server.root) if self.path!='/api/approve' else None
            sid=data.get('scene_id')
            if state is not None and sid is not None and sid not in state['scene_ids']:
                raise WorkflowError('SCENE_NOT_FOUND', 'Scene not found in this project.')
            if state and state['stage']=='scene_design' and state['video_mode']!='long' and self.path in ('/api/continue','/api/feedback','/api/failed-scene-feedback') and not data.get('retry_uncertain') and not data.get('evidence_frame_budget'):
                with store.locked_project(self.server.root) as root:
                    project,_=wf._load(root)
                    cast=registry.get(root,project)
                if not cast or not cast['approved']:
                    if not cast:
                        self.server.enqueue('cast',lambda:registry.generate(self.server.root,data))
                    self.send_json(200,dict(cast_required=True)); return
            if self.path=='/api/script-delete':
                from src.script_history.service import delete
                with self.server.jobs_lock:
                    if any(t['state'] in ('queued','working','pausing') for t in self.server.jobs.values()):
                        raise WorkflowError('JOB_BUSY','Chờ tác vụ đang chạy hoàn tất trước khi xóa kịch bản.')
                    result=delete(self.server.root,data.get('version'),data.get('sha256'))
                self.send_json(200,result); return
            with store.locked_project(self.server.root) as root:
                p,rv=wf._load(root)
                previous=rv.get('web_actions',{}).get(request_id)
                digest=hashlib.sha256(json.dumps([self.path,data],sort_keys=True).encode()).hexdigest()
                if previous:
                    if previous['digest']!=digest: raise WorkflowError('REQUEST_CONFLICT','Request ID reused with different payload')
                    if previous.get('done'): self.send_json(200,dict(ok=True,replayed=True)); return
                rv.setdefault('web_actions',{})[request_id]=dict(digest=digest,done=False)
                wf._save(root,p,rv)
            root=self.server.root; sid=data.get('scene_id'); version=data.get('version'); checksum=data.get('sha256')
            if self.path in ('/api/export-video','/api/export-video-no-music','/api/export-voice-sample'):
                from src.preview import video_export
                rate=video_export._rate(data.get('rate',video_export.DEFAULT_RATE))
                if self.path=='/api/export-video':
                    from src.preview.music import selection
                    music_track=data.get('music_track')
                    selection(music_track)
                    self.server.enqueue('export-video',lambda:video_export.generate(root,rate,music_track=music_track))
                elif self.path=='/api/export-video-no-music':
                    self.server.enqueue('export-video',lambda:video_export.generate_no_music(root,rate))
                else:
                    self.server.enqueue('export-voice-sample',lambda:video_export.sample(root,rate))
            elif self.path=='/api/import-world-model':
                from src.idea.long_form import import_world_model
                with self.server.jobs_lock:
                    if any(t['state'] in ('queued','working','pausing') for t in self.server.jobs.values()):
                        raise WorkflowError('JOB_BUSY','Chờ tác vụ đang chạy hoàn tất trước khi nhập kịch bản.')
                    import_world_model(root)
            elif self.path=='/api/render-world-model-offline':
                from src.scene_design.editorial_scene import generate_world_model
                self.server.enqueue('world-model-offline', lambda:generate_world_model(root))
            elif self.path=='/api/scene-media':
                from src.scene_design.media_scene import set_directive
                with self.server.jobs_lock:
                    if any(t['state'] in ('queued','working','pausing') for t in self.server.jobs.values()):
                        raise WorkflowError('JOB_BUSY','Chờ tác vụ đang chạy hoàn tất trước khi thay tư liệu.')
                    set_directive(root, sid, data.get('directive'))
                    script = next((a for a in reversed(state['artifacts'])
                                   if a['stage'] == 'script' and not a.get('invalidated')), None)
                    if script and script.get('origin') == 'editorial_import':
                        from src.scene_design.editorial_scene import generate_world_model
                        self.server.enqueue('world-model-offline', lambda:generate_world_model(root))
                    else:
                        self.server.continue_scenes(sid)
            elif self.path=='/api/idea-draft':
                from src.idea.service import save_draft
                save_draft(root,data['idea'])
            elif self.path=='/api/script-edit':
                from src.idea.service import edit_script
                edit_script(root, version, scenes=data.get('scenes'), scene_id=sid, narration=data.get('narration'), visual_intent=data.get('visual_intent'), expected_sha256=checksum)
            elif self.path=='/api/start':
                from src.idea.service import apply_idea
                with self.server.jobs_lock:
                    if any(t['state'] in ('queued','working','pausing') for t in self.server.jobs.values()):
                        raise WorkflowError('JOB_BUSY','Đang xử lý. Hãy chờ hoàn tất trước khi bắt đầu lại từ ý tưởng.')
                    apply_idea(root,data['idea'],force_new=True)
                    self.server.jobs.clear()
                    self.server.enqueue('workflow',lambda:wf.run_workflow(root,ai=True,scene_trial=self.server.scene_trial))
            elif self.path=='/api/design-preview':
                from src.scene_design.design_preview import generate
                self.server.enqueue('preview:'+str(sid),lambda:generate(root,sid,version,checksum))
            elif self.path=='/api/preview-build':
                from src.preview.continuous_preview import generate
                with_audio=data.get('with_audio',False)
                keep_duration=data.get('keep_duration',True)
                if type(with_audio) is not bool: raise WorkflowError('INVALID_INPUT','with_audio phải là boolean')
                if type(keep_duration) is not bool: raise WorkflowError('INVALID_INPUT','keep_duration phải là boolean')
                self.server.enqueue('continuous-preview',lambda:generate(root,with_audio=with_audio,keep_duration=keep_duration))
            elif self.path=='/api/music-settings':
                from src.preview.music import configure
                configure(root,data['config'])
                with self.server.jobs_lock:
                    if self.server.jobs.get('continuous-preview',{}).get('state') not in ('working','queued'):
                        self.server.jobs.pop('continuous-preview',None)
            elif self.path=='/api/av-settings':
                from src.preview.av_workflow import configure
                configure(root,data['config'])
                with self.server.jobs_lock:
                    for key in ('voice-sample','continuous-preview'):
                        if self.server.jobs.get(key,{}).get('state') not in ('working','queued'):self.server.jobs.pop(key,None)
            elif self.path=='/api/audio-retry':
                from src.preview.av_workflow import retry_audio
                self.server.enqueue('retry:'+data['call_id'],lambda:retry_audio(root,data['call_id']))
            elif self.path=='/api/audio-sample':
                from src.preview.av_workflow import sample
                self.server.enqueue('voice-sample',lambda:sample(root,data.get('retry_uncertain')))
            elif self.path in ('/api/av-generate','/api/assemble'):
                from src.preview.av_workflow import generate
                self.server.enqueue('c7:'+str(sid),lambda:generate(root,scene_id=sid,retry_uncertain=data.get('retry_uncertain')))
            elif self.path=='/api/feedback':
                if data.get('stage')=='script':
                    record_review(root,'script',version,'request_changes',feedback=data.get('feedback'),expected_sha256=checksum)
                    self.server.enqueue('workflow',lambda:wf.run_workflow(root,ai=True,scene_trial=self.server.scene_trial))
                elif data.get('stage')=='scene_av':
                    from src.preview.av_workflow import reopen,generate
                    reopen(root,sid,version,checksum,data.get('feedback'))
                    self.server.enqueue('c7:'+str(sid),lambda:generate(root,scene_id=sid))
                elif data.get('stage')=='final_video':
                    record_review(root,'final_video',version,'request_changes',feedback=data.get('feedback'),expected_sha256=checksum)
                elif data.get('stage')=='scene_design':
                    record_review(root,'scene_design',version,'request_changes',scene_id=sid,feedback=data.get('feedback'),expected_sha256=checksum)
                    self.server.enqueue('generate:'+str(sid),lambda:wf.run_workflow(root,ai=True,scene_id=sid,scene_trial=self.server.scene_trial))
                else:
                    r=rev.request_revision(root,sid,version,checksum,data.get('feedback'),time_seconds=data.get('time_seconds'),request_id=request_id)
                    self.server.enqueue(r['id'],lambda:rev.resume_revision(root,r['id']))
            elif self.path=='/api/approve':
                result=record_review(root,data['stage'],version,'approve',scene_id=sid,read_seconds=data.get('read_seconds'),expected_sha256=checksum,expected_preview_sha256=data.get('preview_sha256'),include_state=False)
                if data['stage']=='script' and wf.get_status(root)['video_mode'] != 'long':
                    self.server.enqueue('cast',lambda:registry.generate(root,data))
            elif self.path=='/api/scope':
                rev.approve_scope(root,data['revision_id'],data['plan_sha256'],expected_round=data['round'])
                self.server.enqueue(data['revision_id'],lambda:rev.resume_revision(root,data['revision_id']))
            elif self.path=='/api/amend':
                r=rev.amend_revision(root,data['revision_id'],data.get('feedback'),expected_round=data['round'])
                self.server.enqueue(r['id'],lambda:rev.resume_revision(root,r['id']))
            elif self.path=='/api/cancel': rev.cancel_revision(root,data['revision_id'])
            elif self.path=='/api/approve-design':
                rev.approve_design(root,data['revision_id'],sid,checksum,expected_round=data['round'])
                self.server.enqueue(data['revision_id'],lambda:rev.resume_revision(root,data['revision_id']))
            elif self.path=='/api/render-saved':
                from src.scene_design.scene_replay import generate as replay
                if not sid:raise WorkflowError('INVALID_INPUT','Chọn một cảnh trước khi dựng.')
                self.server.enqueue('generate:'+sid,lambda:replay(root,sid,request_id))
            elif self.path=='/api/pause-scene':
                self.server.pause_scene(sid)
            elif self.path=='/api/failed-scene-feedback':
                from src.scene_design.scene_generation import request_failed_feedback
                request_failed_feedback(root,sid,data.get('job_id'),data.get('feedback'))
                self.server.continue_scenes(sid,attempt_id=request_id)
            elif self.path=='/api/continue':
                rid=data.get('revision_id')
                fresh=data.get('new_attempt',False)
                budget=data.get('evidence_frame_budget')
                if budget is not None:
                    from src.scene_design.scene_generation import validate_evidence_budget
                    validate_evidence_budget(budget)
                    if rid or fresh or not sid or data.get('retry_uncertain'):
                        raise WorkflowError('INVALID_INPUT','Evidence collection requires one scene without revision, new attempt or retry')
                if type(fresh) is not bool or fresh and (rid or not sid or data.get('retry_uncertain')):
                    raise WorkflowError('INVALID_INPUT','Lượt mới cần chọn một cảnh và không kèm request chưa rõ kết quả')
                if rid:
                    self.server.enqueue(rid,lambda:rev.resume_revision(root,rid,retry_uncertain=data.get('retry_uncertain')))
                else:
                    self.server.continue_scenes(sid,data.get('retry_uncertain'),request_id if fresh else None,
                        **(dict(evidence_frame_budget=budget) if budget is not None else {}))
            else: raise WorkflowError('INVALID_INPUT','Unknown action')
            with store.locked_project(root):
                p,rv=wf._load(root); rv['web_actions'][request_id]['done']=True; wf._save(root,p,rv)
            self.send_json(200,dict(ok=True))
        except (WorkflowError,ValueError,KeyError,TypeError) as exc:
            self.send_json(409,dict(error=str(exc)))


def serve_review(project_dir,port=8765):
    server=ReviewServer(project_dir,port); print('Trang duyệt: '+server.origin,flush=True)
    server.recover()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
