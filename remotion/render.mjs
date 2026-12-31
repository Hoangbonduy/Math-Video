import fs from 'node:fs';
import {createHash} from 'node:crypto';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {bundle} from '@remotion/bundler';
import {renderMedia, selectComposition} from '@remotion/renderer';

function issueKind(problem = '') {
  if (problem.startsWith('Text overlap between ')) return 'overlap';
  if (problem.includes('clipped or overflows')) return 'clipped';
  if (problem.includes('violates safe margins')) return 'safe_margins';
  if (problem.includes('extends beyond frame')) return 'out_of_frame';
  return problem.split('(')[0].trim().split(/\s+/).slice(0, 4).join(' ');
}

function overlapArea(problem = '') {
  const m = problem.match(/overlapping\s+(\d+)x(\d+)px/);
  return m ? Number(m[1]) * Number(m[2]) : -1;
}

function deduplicateIssues(rawIssues, totalFrames = 0) {
  const grouped = new Map();
  for (const issue of rawIssues) {
    if (!issue) continue;
    const objectIds = Array.isArray(issue.object_ids) ? issue.object_ids : [];
    const kind = issueKind(issue.problem || '');
    const key = `${issue.category || 'layout'}:${objectIds.join(',')}:${kind}`;
    const time = typeof issue.time === 'number' && Number.isFinite(issue.time) ? issue.time : 0;
    const score = overlapArea(issue.problem || '');
    const existing = grouped.get(key);
    if (!existing) {
      grouped.set(key, {
        issue: {...issue},
        kind,
        firstTime: time,
        lastTime: time,
        count: 1,
        bestScore: score,
      });
    } else {
      existing.firstTime = Math.min(existing.firstTime, time);
      existing.lastTime = Math.max(existing.lastTime, time);
      existing.count += 1;
      if (score > existing.bestScore) {
        existing.bestScore = score;
        existing.issue.problem = issue.problem;
      }
    }
  }
  return [...grouped.values()]
    .filter((entry) => {
      if (
        totalFrames >= 15 &&
        (entry.kind === 'overlap' || entry.kind === 'out_of_frame') &&
        entry.count < 4 &&
        entry.lastTime - entry.firstTime <= 0.15
      ) {
        return false;
      }
      return true;
    })
    .map((entry) => {
      const out = {...entry.issue, time: entry.firstTime};
      if (entry.count > 1 && entry.lastTime > entry.firstTime) {
        out.problem = `${out.problem} (e.g. t=${entry.firstTime.toFixed(2)}s..${entry.lastTime.toFixed(2)}s)`;
      }
      return out;
    })
    .slice(0, 20);
}

const request=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const base=path.dirname(fileURLToPath(import.meta.url));
const jobs=path.join(base,'.jobs');fs.mkdirSync(jobs,{recursive:true});
const work=fs.mkdtempSync(path.join(jobs,'render-'));

const leanWebpack = config => ({...config,optimization:{...config.optimization,minimize:false}});

async function editorialBundle() {
 const entryPoint=path.join(base,'src','EditorialRoot.tsx');
 const hash=createHash('sha256');
 for(const file of ['src/EditorialRoot.tsx','src/EditorialScene.tsx','package-lock.json','render.mjs']){
  hash.update(fs.readFileSync(path.join(base,file)));
 }
 const cached=path.join(jobs,'editorial-'+hash.digest('hex').slice(0,24));
 if(fs.existsSync(path.join(cached,'index.html'))) return cached;
 const staged=await bundle({enableCaching:false,entryPoint,outDir:path.join(work,'bundle'),webpackOverride:leanWebpack});
 try {
  fs.renameSync(staged,cached);
 } catch (error) {
  if (!fs.existsSync(path.join(cached,'index.html'))) throw error;
 }
 return cached;
}

try {
 const {settings}=request;
 const duration=settings.durationInFrames;
 let imports, component, publicDir, serveUrl, inputProps;
 let kit = 'src/kit.tsx';
 if (request.media_asset) {
  const asset=request.media_asset;
  const name='source'+path.extname(asset.path);
  publicDir=path.join(work,'public');
  fs.mkdirSync(publicDir);
  fs.copyFileSync(asset.path,path.join(publicDir,name));
  const mediaComponent=asset.kind==='video'?'VideoScene':'MediaScene';
  imports='import {'+mediaComponent+'} from '+JSON.stringify(path.join(base,'src',mediaComponent))+';';
  component='<'+mediaComponent+' {...'+JSON.stringify({name,kind:asset.kind,start:asset.start||0,
    excerpt:asset.excerpt||0,title:asset.title,sourceName:asset.source_name||asset.author||''})+'}/>';
 } else if (request.editorial_scene) {
  inputProps={...request.editorial_scene,renderWidth:settings.pixel_width,renderHeight:settings.pixel_height,
    frames:duration,renderFps:settings.frame_rate};
  serveUrl=await editorialBundle();
 } else {
  const source=path.join(work,'scene.tsx');fs.copyFileSync(request.scene_file,source);
  const wide=settings.frame_height===9 && settings.pixel_width>settings.pixel_height;
  const [canvas,module]=wide?['LandscapeCanvas','LandscapeCanvas']:['SceneCanvas','Root'];
  imports='import {'+canvas+'} from '+JSON.stringify(path.join(base,'src',module))+'; import {GeneratedScene} from "./scene";';
  component='<'+canvas+' Scene={GeneratedScene}/>';
  const marker = fs.readFileSync(source,'utf8').split('\n',1)[0];
  if (!wide && marker.startsWith('// axiora:ivory-25d-v2 ')) {
    kit = 'src/shorts/index.tsx';
    const clip = JSON.parse(marker.slice('// axiora:ivory-25d-v2 '.length));
    imports += 'import {RigStage} from '+JSON.stringify(path.join(base,'src/rig/Stage.jsx'))+'; import {StageBackground} from "./kit"; const RigScene=()=> <StageBackground><div style={{position:"absolute",inset:0,transform:"translateY(-140px)"}}><RigStage clip={'+JSON.stringify(clip)+'}/><GeneratedScene/></div></StageBackground>;';
    component='<SceneCanvas Scene={RigScene}/>';
  }
  if (!wide && marker==='// axiora:ivory-25d-v1') {
    kit = 'src/shorts/index.tsx';
    imports += 'import {StageBackground} from "./kit"; const IvoryScene=()=> <StageBackground><GeneratedScene/></StageBackground>;';
    component='<SceneCanvas Scene={IvoryScene}/>';
  }
 }
 if (!serveUrl) {
 fs.writeFileSync(path.join(work,'index.tsx'),`import React from 'react';
 import {registerRoot,Composition} from 'remotion';
 ${imports}
 const Root=()=> <Composition id="GeneratedScene" component={()=> ${component}} width={${settings.pixel_width}} height={${settings.pixel_height}} fps={${settings.frame_rate}} durationInFrames={${duration}}/>;
 registerRoot(Root);`);
 console.log("Bundling Remotion scene");
 // Each render has a unique entry point, so persistent cache cannot be reused.
 serveUrl=await bundle({publicDir,enableCaching:false,entryPoint:path.join(work,'index.tsx'),outDir:path.join(work,'bundle'),webpackOverride:c=>({...leanWebpack(c),resolve:{...c.resolve,alias:{...c.resolve?.alias,'./kit':path.join(base,kit)}}})});
 }
 console.log("Selecting composition",serveUrl);
 const composition=await selectComposition({serveUrl,inputProps,id:'GeneratedScene',browserExecutable:request.browser_executable});
 const samples=new Map(), rigs=new Map();
 console.log("Rendering video",request.expected_video);
 await renderMedia({serveUrl,composition,inputProps,browserExecutable:request.browser_executable,codec:'h264',
  outputLocation:request.expected_video,concurrency:request.editorial_scene ? 3 : 2,
  onBrowserLog:log=>{
    if(log.text.includes('AX_RIG:')) {
      const row=JSON.parse(log.text.split('AX_RIG:')[1]);
      rigs.set(row.frame,row);
    }
    const i=log.text.indexOf('MATH_VIDEO_LAYOUT:');if(i>=0){try{const row=JSON.parse(log.text.slice(i+18));samples.set(row.frame,row);}catch{}}},
  chromiumOptions:{gl:'swangle'}});
 console.log("Rendered video");
 const rows=[...samples.values()].sort((a,b)=>a.frame-b.frame);
 const issues=deduplicateIssues(rows.flatMap(r=>r.issues||[]), rows.length);
 const telemetry={rig:[...rigs.values()].sort((a,b)=>a.frame-b.frame),checked_frames:rows.length,object_ids:[...new Set(rows.flatMap(r=>Object.keys(r.objects)))],samples:rows,issues,events:[],candidates:[]};
 fs.writeFileSync(request.report_path,JSON.stringify({status:'success',layout_telemetry:telemetry}));
} catch(e){console.error(e);fs.writeFileSync(request.report_path,JSON.stringify({status:'failed',error:String(e.stack||e)}));process.exitCode=1;}
finally {fs.rmSync(work,{recursive:true,force:true});}

// The Python supervisor reaps Chromium children after this CLI exits.
process.exit(process.exitCode || 0);
