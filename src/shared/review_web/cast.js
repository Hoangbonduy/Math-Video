let castTab=0, castTimer;
async function renderCast(){
  clearInterval(castTimer);
  const page=$('cast-page');
  page.replaceChildren();
  const value=context.cast;
  const busy=workflowBusy || state.stage!=='scene_design';
  const dirty=new Set();
  function saved(except){
    if([...dirty].every(id=>id===except))return true;
    alert('Hãy lưu mẫu đang chỉnh trước khi tiếp tục.');
    return false;
  }
  const submit=(op,fields={})=>saved(op==='edit'?fields.id:null)&&action('cast',{op,revision:value?.revision,...fields});
  if(state.video_mode==='long'||state.stage==='script'){
    el('p','Bộ mẫu dành cho Short đã duyệt kịch bản.',page);return;
  }
  if(workflowTasks.cast?.error) el('p',workflowTasks.cast.error,page,'preview-build-error');
  if(!value){
    if(workflowBusy) el('p','Đang phân tích kịch bản và tạo bộ mẫu…',page);
    else button(page,'Tạo bộ mẫu từ kịch bản',()=>submit('generate'),'primary').disabled=busy;
    return;
  }
  const {draw}=await import('/motion.mjs');
  if(currentPage!=='cast'||context.cast!==value) return;
  clearInterval(castTimer);
  const tabs=el('div',undefined,page,'actions');
  ['Nhân vật','Động vật & đồ vật','Bối cảnh','Diễn thử'].forEach((name,i)=>
    button(tabs,name,()=>{if(saved()){castTab=i;renderCast();}},castTab===i?'primary':''));
  const grid=el('div',undefined,page,'cast-grid');
  const players=[];
  const rehearsal=castTab===3;
  const groups=rehearsal?state.scene_ids.map(id=>({id,assets:value.assets.filter(a=>a.scenes.includes(id))})):
    value.assets.filter(a=>castTab===(a.kind==='person'?0:a.kind==='environment'?2:1)).map(a=>({id:a.id,assets:[structuredClone(a)]}));
  if(!groups.length) el('p','Kịch bản không có mẫu thuộc nhóm này.',grid);
  for(const {id,assets} of groups){
    const a=assets[0], box=el('article',undefined,grid,'card');
    el('h3',rehearsal?'Diễn thử · '+id:a.name,box);
    if(!a){el('p','Cảnh minh họa bằng sơ đồ.',box);continue;}
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    box.append(svg);
    const actions=el('div',undefined,box,'actions');
    let slow=false, frame=0, view='quarter', mood='calm', motion='idle';
    button(actions,'Phóng to / thu nhỏ',()=>svg.classList.toggle('large'));
    button(actions,'Phát chậm / thường',()=>{slow=!slow;});
    const select=(title,values,onchange)=>{
      const label=el('label',title,box), input=el('select',undefined,label);
      for(const [key,title] of Object.entries(values)) el('option',title,input).value=key;
      input.onchange=()=>onchange(input.value);
    };
    if(assets.some(asset=>asset.kind==='person')){
      select('Góc nhìn',{quarter:'Góc ¾',front:'Chính diện',left:'Trái',right:'Phải',back:'Sau lưng'},v=>view=v);
      select('Biểu cảm',{calm:'Bình thường',smile:'Vui',surprise:'Ngạc nhiên',sleepy:'Ngủ',upset:'Khó chịu',doubt:'Nghi ngờ'},v=>mood=v);
      select('Động tác',{idle:'Thở',reach:'Với tay',rise:'Ngồi dậy',walk:'Đi bộ',swat:'Vung tay'},v=>motion=v);
    }
    const target=assets.find(item=>item.kind==='prop');
    if(rehearsal && target) motion='reach';
    players.push(()=>{
      frame=(frame+(slow?1:2))%120;
      const u=(1-Math.cos(frame*Math.PI/60))/2;
      const tracks=assets.map(item=>{
        const person=item.kind==='person';
        const key={x:item.x,y:item.y,angle:person&&motion==='rise'?80*(1-u):0,head:3*u,gaze:u,visible:true,
          active:!person&&u>.8,mood,view,action:person?motion:'idle',target:target?.id,
          handX:motion==='swat'?item.x+110*u:0,handY:motion==='swat'?item.y-180*u:0,height:0};
        return {id:item.id,keys:[{...key,at:0},{...key,at:1}]};
      });
      const scene=draw({assets,tracks,cameraX:450,cameraY:800,zoom:1},frame,120);
      svg.innerHTML=scene.svg;
      const bounds=svg.getBBox();
      svg.setAttribute('viewBox',rehearsal?'0 140 900 1600':a.kind==='person'?
        [a.x-270*a.scale,a.y-270*a.scale,540*a.scale,540*a.scale].join(' '):
        [bounds.x-12,bounds.y-12,bounds.width+24,bounds.height+24].join(' '));
    });
    if(rehearsal)continue;
    const locked=value.locked.includes(id);
    el('p',id+' · '+a.scenes.join(', '),box,'muted');
    for(const [key,title] of Object.entries({color:'Màu chính',accent:'Màu nhấn',scale:'Tỷ lệ',x:'X',y:'Y',
      ...(a.kind==='person'?{hair:'Tóc',skin:'Da',arm:'Tay',leg:'Chân',hat:'Mũ',scarf:'Khăn'}:{anchorX:'Neo X',anchorY:'Neo Y'})})){
      const input=el('input',undefined,el('label',title,box));
      input.type=typeof a[key]==='boolean'?'checkbox':typeof a[key]==='string'?'color':'number';
      input.onfocus=()=>{if(!saved(id))input.blur();};
      input.step='any';input.value=a[key];input.checked=!!a[key];input.disabled=locked||busy;
      input.oninput=()=>{
        if(input.type==='number' && !Number.isFinite(input.valueAsNumber))return;
        if(!saved(id)){input.value=a[key];input.checked=!!a[key];return;}
        dirty.add(id);
        a[key]=input.type==='checkbox'?input.checked:input.type==='number'?input.valueAsNumber:input.value;
      };
    }
    const note=el('textarea',undefined,box);
    note.placeholder='Góp ý cho AI sửa riêng mẫu này';
    const bar=el('div',undefined,box,'actions');
    button(bar,'Lưu chỉnh sửa',()=>submit('edit',{id,asset:a}),'primary').disabled=locked||busy;
    button(bar,'AI tạo lại',()=>submit('generate',{id,feedback:note.value})).disabled=locked||busy;
    button(bar,locked?'Mở khóa':'Khóa mẫu',()=>submit('lock',{id})).disabled=busy;
    if(value.revision>1){
      let version=value.revision-1;
      select('Lịch sử bộ mẫu',Object.fromEntries(Array.from({length:version},(_,i)=>['v'+(version-i),'Bản '+(version-i)])),v=>version=Number(v.slice(1)));
      button(bar,'Khôi phục mẫu',()=>submit('restore',{id,version})).disabled=locked||busy;
    }
  }
  const paint=()=>{if(currentPage!=='cast'){clearInterval(castTimer);return;}players.forEach(fn=>fn());};
  paint();castTimer=setInterval(paint,67);
  const footer=el('section',undefined,page,'card');
  el('p','Phiên bản '+value.revision+(value.approved?' · Đã duyệt':' · Chờ duyệt'),footer);
  if(!value.approved)button(footer,'Duyệt bộ mẫu và tạo cảnh',async()=>{
    if(await submit('approve'))navigate('design');
  },'primary').disabled=busy;
  else button(footer,'Mở thiết kế cảnh',()=>saved()&&navigate('design'),'primary');
}