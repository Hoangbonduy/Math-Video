// Shared by the model sheet, rehearsals and frame-by-frame rendering.
const rad = Math.PI / 180;
const ink = '#182d47';
const add = ([x,y],[a,b]) => [x+a,y+b];
const sub = ([x,y],[a,b]) => [x-a,y-b];
const mul = ([x,y],s) => [x*s,y*s];
const len = p => Math.hypot(...p);
const unit = p => mul(p,1/(len(p)||1));
const dir = a => [Math.cos(a*rad),Math.sin(a*rad)];
const rot = ([x,y],a) => add(mul(dir(a),x),mul(dir(a+90),y));
const circle = ([x,y],r,c) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`;
const oval = ([x,y],w,h,c) => `<ellipse cx="${x}" cy="${y}" rx="${w}" ry="${h}" fill="${c}"/>`;
const line = (p,q,w,c) => `<path d="M${p}L${q}" stroke="${c}" stroke-width="${w}" stroke-linecap="round"/>`;
const group = (p,angle,body,scale=1) => `<g transform="translate(${p.join(' ')}) rotate(${angle}) scale(${scale})">${body}</g>`;
const path = (d,c,w=2) => `<path d="${d}" fill="${c}" stroke="${ink}" stroke-width="${w}" stroke-linejoin="round"/>`;
const blend = (a,b,t) => a+(b-a)*t;

export function pose(keys,t) {
  const i=keys.findIndex(k=>k.at>t);
  if(i<1) return {...keys[i===0?0:keys.length-1]};
  const a=keys[i-1], b=keys[i], u=(t-a.at)/(b.at-a.at);
  const p={...a};
  const travel=['fly','walk','run','throw','bounce'].includes(a.action);
  for(const k of ['x','y','angle','head','gaze','handX','handY'])
    p[k]=blend(a[k],b[k],travel?u:u*u*(3-2*u));
  // Interpolate the weight of an explicit wrist goal. (0,0) means relaxed.
  const handA=!!(a.handX||a.handY), handB=!!(b.handX||b.handY);
  if(handA!==handB){
    const hand=handA?a:b;
    p.handX=hand.handX;p.handY=hand.handY;
    p.handWeight=blend(+handA,+handB,u*u*(3-2*u));
  }
  if(['throw','jump','bounce'].includes(a.action)) p.y-=4*a.height*u*(1-u);
  return p;
}

export function solve(start,goal,L,side) {
  const delta=sub(goal,start);
  const axis=len(delta)>0?unit(delta):[0,1];
  const d=Math.min(2*L,len(delta));
  const end=add(start,mul(axis,d));
  const mid=add(add(start,mul(axis,d/2)),mul(rot(axis,90),side*Math.sqrt(Math.max(0,L*L-d*d/4))));
  return [mid,end];
}

function face(a,p,f) {
  const look=p.view==='left'?-1:1;
  const side=['right','left'].includes(p.view);
  const back=p.view==='back';
  const blink=f%113>109 || p.mood==='sleepy';
  const eye=p.mood==='surprise'?9:6;
  let s=circle([0,0],57,ink)+circle([0,0],54,back?a.hair:a.skin);
  if(!back){
    if(side) s+=path('M49 -5 Q70 7 52 11 L46 10',a.skin,1);
    s+=path(side?'M-54 11 Q-68 -53 -3 -56 Q35 -58 51 -20 L22 -28 Q6 -8 -17 -8 L-25 22 Z':
      'M-53 -8 Q-59 -59 1 -54 Q50 -56 54 -8 L33 -30 Q-4 -12 -24 -24 Z',a.hair);
    s+=circle([side?-18:-48,7],12,a.skin)+circle([side?-20:-49,8],5,'#9d473950');
    const offset=side?31:p.view==='quarter'?12:0;
    for(const x of (side?[31]:[offset-17,offset+17])){
      s+=line([x-7,-12],[x+7,p.mood==='doubt'?-18:-13],3,a.hair);
      s+=blink?line([x-5,1],[x+5,1],3,ink):oval([x+p.gaze*3,1],4,eye,ink)+circle([x+p.gaze*3+1,-1],1.3,'white');
    }
    s+=p.mood==='surprise'?oval([offset,25],5,7,ink):path(`M${offset-9} 24 q9 ${p.mood==='smile'?12:p.mood==='upset'?-8:3} 18 0`,'none',3);
  }
  if(a.hat) s+=path('M-55 -27 Q-53 -80 0 -73 Q48 -72 55 -26 Z',a.hair)+line([-52,-26],[52,-26],14,ink)+circle([0,-75],10,a.accent);
  return `<g transform="scale(${look} 1)">${s}</g>`;
}

function human(a,p,f,targets,report,feet,carry,plant) {
  const s=a.scale, hip=[p.x,p.y], side=p.view==='left'?-1:1;
  const running=p.action==='run', moving=running||p.action==='walk';
  const step=f/(running?12:21);
  const breath=1.4*Math.sin(f*.12);
  const neck=add(hip,mul(dir(p.angle-90),(132+breath)*s));
  const head=add(neck,mul(dir(p.angle+p.head-90),49*s));
  const shoulder=add(hip,mul(dir(p.angle-90),101*s));
  let far='',near='';
  const upright=Math.abs(p.angle)<20;
  const limb=(base,goal,L,bend,w,col)=>{
    const [joint,end]=solve(base,goal,L,bend);
    if(Math.max(Math.abs(len(sub(joint,base))-L),Math.abs(len(sub(end,joint))-L))>.01*L)
      report('Sai chiều dài xương');
    const draw=(size,color)=>line(base,joint,size,color)+line(joint,end,size*.87,color);
    return {end,svg:draw((w+4)*s,ink)+draw(w*s,col)};
  };
  let legs='';
  for(const k of [-1,1]){
    const origin=add(hip,mul(dir(p.angle),18*k*s));
    const phase=(step+(k===1?1:0))%2;
    const stride=a.leg*(running?1.3:.8);
    const lift=moving && phase>1?Math.sin((phase-1)*Math.PI):0;
    const dx=moving?stride*(phase<1?.5-phase:phase-1.5):0;
    const standing=upright && p.action!=='sit';
    let foot=add(origin,mul(rot([dx*side,a.leg*(p.action==='sit'?1:1.82)-lift*40],standing?0:p.angle),s));
    if(moving && standing && phase<1){
      // Plant the toe at the start of the support phase, even on an eased path.
      const start=f-Math.round(phase*(running?12:21));
      const saved=plant(Math.max(0,start));
      foot=add([saved.x,saved.y],mul([k*18+stride*.5*side,a.leg*1.82],s));
    }
    const leg=limb(origin,foot,a.leg*s,-side,33,k===1?'#355372':'#263c56');
    legs+=leg.svg+oval(add(leg.end,[7*s*side,0]),24*s,11*s,ink);
    if(standing && (moving?phase<1:p.action==='idle')) feet[a.id+'_'+k]=leg.end;
    if(standing && moving && phase<1 && len(sub(leg.end,foot))>3) report('Chân trụ vượt tầm');
    const base=add(shoulder,mul(dir(p.angle),k*18*s));
    const target=targets[p.target];
    const contact=k===1 && ['press','push','pull','reach','hold'].includes(p.action);
    let goal=add(base,mul(rot([k*35-side*dx,a.arm*1.65],p.angle),s));
    if(p.action==='lie'||p.action==='rise'||p.angle>60)
      goal=add(base,mul([k===1?36:-82,70],s));
    if(k===1 && (p.handX||p.handY)) goal=add(goal,mul(sub([p.handX,p.handY],goal),p.handWeight??1));
    if(contact){
      if(!target) report('Thiếu điểm tiếp xúc');
      else if(p.action!=='hold') goal=target;
    }
    const arm=limb(base,goal,a.arm*s,side,28,a.color);
    if(contact && p.action==='hold' && target) carry[p.target]=arm.end;
    if(contact && len(sub(arm.end,goal))>4) report('Tay không chạm đích trong tầm với');
    const hand=arm.svg+circle(arm.end,15*s,a.skin)+circle(add(arm.end,[9*s*side,-9*s]),6*s,a.skin);
    if(k===1) near=hand; else far=hand;
  }
  const torso=group(hip,p.angle,path('M-40 4 Q-47 -60 -42 -105 Q-37 -133 0 -128 Q39 -132 42 -105 L40 4 Q0 18 -40 4Z',a.color,3)+
    path('M-40 1 L-42 -100 Q-28 -55 -13 6 Z','#19304728',0)+line([0,-100],[0,-6],2,'#142e4844'),s);
  const scarf=a.scarf?line(add(neck,[-24*s,0]),add(neck,[23*s,0]),19*s,a.accent)+
    line(neck,add(neck,[-38*s*side,(31+5*Math.sin(f*.15))*s]),15*s,a.accent):'';
  const ground=standingShadow(hip,s,a.leg,p,side);
  return ground+legs+far+torso+line(shoulder,head,34*s,a.skin)+scarf+group(head,p.angle+p.head,face(a,p,f),s)+near;
}

function standingShadow(hip,s,leg,p,side){
  if(Math.abs(p.angle)>25) return '';
  const radius=p.action==='jump'?47:81;
  return oval(add(hip,[5*side,(leg*1.82+9)*s]),radius*s,10*s,'#13284426');
}

export function draw(clip,f,count) {
  const t=f/Math.max(1,count-1), issues=[],feet={},carry=Object.create(null),targets=Object.create(null),states=Object.create(null);
  for(const a of clip.assets){
    if(!/^[a-z][a-z0-9_]*$/.test(a.id) || ![a.hair,a.skin,a.accent,a.color].every(c=>/^#[a-f0-9]{6}$/i.test(c)) ||
       !/^[0-9MmZzLlHhVvCcSsQqTtAaEe., +\-\n]*$/.test(a.shape)) throw Error('Mẫu SVG không hợp lệ');
    const p=states[a.id]=pose(clip.tracks.find(track=>track.id===a.id).keys,t);
    if(![a.scale,a.leg,a.arm,p.angle,p.head,p.x,p.y,p.handX,p.handY,clip.zoom,clip.cameraX,clip.cameraY].every(Number.isFinite))
      throw Error('Tọa độ không hợp lệ');
    if(p.visible) targets[a.id]=add([p.x,p.y],mul(rot([a.anchorX,a.anchorY],p.angle),a.scale));
  }
  const people=Object.create(null);
  for(const a of clip.assets){
    if(a.kind==='person' && states[a.id].visible)
      people[a.id]=human(a,states[a.id],f,targets,m=>issues.push([a.id,m]),feet,carry,
        frame=>pose(clip.tracks.find(track=>track.id===a.id).keys,frame/Math.max(1,count-1)));
  }
  let svg='';
  for(const a of clip.assets){
    const p=states[a.id];
    if(!p.visible) continue;
    const pos=carry[a.id]?sub(carry[a.id],sub(targets[a.id],[p.x,p.y])):[p.x,p.y];
    let body=people[a.id];
    if(a.kind==='insect'){
      const wing=12+10*Math.sin(f*2.3);
      body=group(pos,p.angle,oval([4,-12],wing,7,a.accent)+oval([-6,-9],7,13,a.accent)+
        path('M-24 4L-9 0M-12 15L-4 1L13 17M12 14L6 0L23 10','none')+
        oval([6,0],13,5,a.color)+circle([-7,0],6,ink),a.scale);
    } else if(a.kind!=='person'){
      const shape=path(a.shape,p.active?a.accent:a.color);
      const shadow=group([3,5],0,'<g opacity=".13">'+path(a.shape,ink)+'</g>');
      body=group(pos,p.angle,shadow+shape,a.scale);
    }
    svg+='<g data-object-id="'+a.id+'">'+body+'</g>';
  }
  return {svg:`<g transform="translate(450 800) scale(${clip.zoom}) translate(${-clip.cameraX} ${-clip.cameraY})">${svg}</g>`,issues,feet};
}
