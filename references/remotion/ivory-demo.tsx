// axiora:ivory-25d-v1
import React from 'react';
import {useCurrentFrame} from 'remotion';
import {Camera, Character, Street, Measure, ease, reaction, palette as p} from './kit';

const An = {hat:'#233B64',scarf:'#B73D45',coat:'#FAF8EA'};
const title=(text:string,tag:string)=><g textAnchor="middle" fontWeight="bold">
  <text x="420" y="205" fill={p.teal} fontSize="28" letterSpacing="4">{tag}</text>
  <text x="420" y="305" fontSize="50" fill={p.ink}>{text}</text>
</g>;

function Listener({f}:{f:number}) {
 const pose=reaction(f,27);
 const close=f>=21 && f<132;
 const found=f>=132;
 const glance=pose.gaze-1+ease(f,83,95);
 const crowd=<>{[0,1,2,3,4,5].map((i)=>
   <Character key={i} id={'extra'+i} x={i*118+174+Math.sin(f/40+i)*25} y={945-i%2*36}
     scale={.47} walk={f/10+i} back coat={['#A1BABA','#C8A88F','#8094AE'][i%3]}/>)}</>;
 return <>
   <Camera x={close?5+ease(f,21,131)*16:0} zoom={close?1.03+ease(f,22,130)*.09:1}
    back={<Street/>} front={<Street near/>}>
    {crowd}
    {found?<><Character id="friend" x={565} y={1050} scale={1.45} mood="joy" coat="#00796B"
      arms={[134+Math.sin(f/3)*13,0]} elbows={[28,0]}/>
      <Character id="an" x={227} y={1600} crop back scale={2.85} {...An}/>
      <text data-object-id="call" x="546" y="388" fontSize="62" fontWeight="bold" fill={p.teal}>An!</text></>:
      close?<><Character id="an" {...An} x={414} y={1950} scale={3.52} crop {...pose}
        gaze={glance} turn={pose.turn*.68+ease(f,94,107)*.32} mood={f<30?'joy':'surprise'} />
        {[0,1,2].map(i=><path key={i} d={'M'+(731+22*i)+' 644q44 59 0 118'}
          stroke={p.action} fill="none" strokeWidth="9" strokeLinecap="round"
          opacity={1-ease(f,30+i*7,58+i*7)}/>)}</>:
        <><Character id="an" {...An} x={492} y={1110} scale={1.76} mood="joy" gaze={-1} talk
          arms={[26+Math.sin(f/5)*16,-6]} elbows={[50,0]}/>
          <Character id="pal" x={188} y={1260} scale={2.02} back coat="#7961B5"/></>}
   </Camera>
   <Camera locked>{title(found?'Ra là bạn mình!':'Ai vừa gọi thế?', '01   /   LẮNG NGHE')}</Camera>
 </>;
}

function Moon({f}:{f:number}) {
 const line=ease(f,69,130);
 const grow=ease(f,214,244);
 const measure=(f>=130&&f<207)||f>=318;
 return <Camera locked>
   {title(f<130?'Trăng nào to hơn?':f<207?'Hai hình bằng nhau':f<318?'Thử đoán lần nữa':f<369?'Đo lần hai':'A lớn hơn 12%', '02   /   QUAN SÁT')}
   <path d="M-20 966L110 827L276 940L450 760L643 930L805 810L950 954V1060H-20Z" fill="#D7E8E7"/>
   <path d="M-20 980L125 950L300 978L628 892L760 982L920 928V1060H-20Z" fill="#A8C9CA"/>
   {f>=318&&<path d={'M130 920h'+(224*ease(f,318,360))+'M492 920h'+(200*ease(f,318,360))}
      stroke={p.teal} strokeWidth="15" strokeLinecap="round"/>}
   {[0,1].map(i=>{
      const d=i?200:200+Math.round(grow*24);
      const x=242+350*i, y=666+(i?130:-130)*(1-line);
      return <g key={i}>
       <text x={x} y={y-142} fontWeight="bold" textAnchor="middle" fill={i?p.compare:p.teal} fontSize="44">{i?'B':'A'}</text>
       <g data-object-id={'moon'+i} transform={'translate('+x+' '+y+') scale('+d/200+')'}>
        <circle r="99" fill="#FFE19B" stroke="#A56A24" strokeWidth="2"/>
        <path d="M-62 76A98 98 0 0 0 71 -68Q115 60 -62 76" fill="#ECB767"/>
        {[[19,32,27],[-50,-13,16],[-28,-45,10],[41,-41,19],[-46,48,12]].map(([cx,cy,r],k)=>
          <circle key={k} {...{cx,cy,r}} fill="#EDBF70" stroke="#F8D388" strokeWidth="4"/>)}
       </g>
       {measure&&<Measure id={'ruler'+i} x={x-d/2} y={813} width={d}/>}
      </g>;
   })}
   <text textAnchor="middle" x="420" y="1120" fill={p.ink} fontSize="31">{f<318?'So sánh đường kính hai hình':'12% là mức tăng của hình vẽ'}</text>
 </Camera>;
}

function Queue({f}:{f:number}) {
 const run=Math.max(0,Math.min(2,Math.floor((f-45)/90)));
 const t=f-45-run*90, winners=[2,1,0], labels=['Trái','Giữa','Phải'];
 const done=t>=64, end=f>=315;
 return <Camera locked>
   {title(end?'Hàng bên thắng: 2/3':done?labels[winners[run]]+' về nhất!':'Bạn chọn hàng giữa', '03   /   XÁC SUẤT')}
   <text x="420" y="373" fontSize="29" fill={p.muted} textAnchor="middle">Cơ hội như nhau, không hòa</text>
   {labels.map((name,i)=>{
     const x=190+i*229;
     const win=winners[run]===i;
     return <g key={i}>
       <rect x={x-99} y="425" rx="39" width="198" height="595" fill={i===1?p.tint:'#EBEAE5'} stroke={i===1?p.teal:'#D5D2C8'} strokeWidth="3"/>
       <text x={x} y="485" fontSize="35" fontWeight="bold" fill={p.ink} textAnchor="middle">{name}</text>
       {[0,1,2].map(j=>{
          const progress=win?ease(t,j*15,j*15+34):ease(t,10,57)*.16;
          const you=i===1&&j===2;
          return progress>=1?null:<g key={j} transform={'translate('+x+' '+(680+j*152-(150+j*152)*progress)+') scale('+(1-ease(progress*100,63,100))+')'}>
            <Character id={'person'+i+j} x={0} y={0} scale={.36} walk={progress*16}
             coat={you?p.teal:['#BA7957','#8473B3','#467499'][(i+j)%3]}/>
            {you&&<text x="0" y="-65" fontWeight="bold" fontSize="19" fill="white" textAnchor="middle">BẠN</text>}
          </g>;
       })}
       {win&&done&&<path d={'M'+(x-50)+' 732l31 38 75 -100'} stroke={p.teal} strokeWidth="24" fill="none" strokeLinecap="round"/>}
       <text x={x} y="1100" fontSize="33" fill={i<run||i===run&&done?(winners[i]===1?p.teal:p.compare):p.muted} fontWeight="bold" textAnchor="middle">
        {i<run||i===run&&done?labels[winners[i]]:'Lượt '+(i+1)}</text>
     </g>;
   })}
 </Camera>;
}

export const GeneratedScene=()=>{
 const f=useCurrentFrame();
 return f<168?<Listener f={f}/>:f<588?<Moon f={f-168}/>:<Queue f={f-588}/>;
};
