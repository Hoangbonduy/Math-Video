import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';

export type EditorialProps = {
  kind: 'cup' | 'compare' | 'concept' | 'plan' | 'ball' | 'game' | 'road';
  variant: number;
  heading: string;
  beats: string[];
  terms: string[];
};

const blue = '#66DBEF', green = '#65E0A2', gold = '#FFC76B', red = '#FF8D94';
const ink = '#EDF5FF', dim = '#456986', navy = '#10243A';

const Text: React.FC<{x: number; y: number; size?: number; fill?: string; children: React.ReactNode}> =
  ({x, y, size = 32, fill = ink, children}) => <text x={x} y={y} textAnchor="middle" fontSize={size} fontWeight={650} fill={fill}>{children}</text>;

const Cup: React.FC<{x: number; y: number; a?: number; color?: string}> =
  ({x, y, a = 0, color = blue}) => <g transform={'translate(' + x + ' ' + y + ') rotate(' + a + ')'}>
    <path d="M52,-63 q57,-10 47,28 q-5,28 -48,24" fill="none" stroke={color} strokeWidth="11"/>
    <path d="M-50,-80 L-36,0 H36 L52,-80 Z" fill="#326078" stroke={color} strokeWidth="8" strokeLinejoin="round"/>
    <path d="M-44,-48 Q0,-58 45,-48 L37,-7 H-35Z" fill={blue} opacity=".55"/>
    <ellipse cy="-77" rx="50" ry="10" fill="#112C43" stroke={color} strokeWidth="5"/>
    <path d="M-35,-52 L-29,-14" stroke={ink} strokeWidth="4" opacity=".55"/>
  </g>;

const Arm: React.FC<{x: number; y: number; wide?: boolean}> =
  ({x, y, wide}) => <g fill="none" stroke={gold} strokeWidth="13" strokeLinecap="round" strokeLinejoin="round">
    <path d={'M1320 250 L1210 290 L' + (x + 65) + ' ' + (y - 40) + ' L' + x + ' ' + y}/>
    <circle cx="1210" cy="290" r="18" fill={navy}/>
    <path d={wide ? 'M'+x+' '+y+' l-43 -25 -35 20 m78 5 l-43 29 -35 -13' : 'M'+x+' '+y+' l-38 -20 -24 7 m62 13 l-38 22 -24 -8'}/>
  </g>;

const CupShot: React.FC<{p: number; beat: number; variant: number}> = ({p, beat, variant}) => {
  const runs = variant === 1, finale = variant >= 18;
  const cupX = runs ? 650 + p * 390 : finale && beat === 0 ? 1020 + p * 35 : 1020 - (beat === 2 ? p * 290 : 0);
  return <g>
    <path d="M210 530 H1110 V626 H210Z" fill="#24455A" stroke={dim} strokeWidth="5"/>
    <path d="M1110 498 V664" stroke={red} strokeWidth="5" strokeDasharray="14 10"/>
    <path d="M285 530 H1050 L1013 510 968 530" fill="none" stroke={gold} strokeWidth="8"/>
    <path d="M500 636 v66 m532 -66 v66" stroke={dim} strokeWidth="18" strokeLinecap="round"/>
    {beat > 0 && <Arm x={1340 - p * (finale ? 420 : 260)} y={385 + p * 75} wide={beat === 2}/>}
    <Cup x={cupX} y={521} a={runs && beat === 1 ? p * 15 : finale && beat === 0 ? p * 19 : 0}/>
    {beat > 0 && <path d="M1130 474 Q1070 370 850 427" fill="none" stroke={green} strokeWidth="5" strokeDasharray="14 10"/>}
  </g>;
};

const Compare: React.FC<{p: number; beat: number; terms: string[]}> = ({p, beat, terms}) =>
  <g>{[0, 1].map(i => {
    const x = 180 + i * 684;
    const spread = i ? 410 : 225;
    return <g key={i}>
      <rect x={x} y="270" width="568" height="365" rx="20" fill={navy} stroke={dim} strokeWidth="3"/>
      <Text x={x + 284} y={335} fill={i ? gold : blue}>{terms[i]}</Text>
      <path d={'M'+(x+60)+' 527 h448'} stroke={dim} strokeWidth="9" strokeLinecap="round"/>
      <path d={'M'+(x+505)+' 417 v145'} stroke={red} strokeWidth="4" strokeDasharray="9 8"/>
      {beat > 0 && Array.from({length: 4}, (_, j) => <circle key={j}
        cx={x+88+spread*(i ? j/4 : 1-0.56**j)} cy="568" r="5" fill={i ? gold : green}/>)}
      <Cup x={x+94+p*spread} y={520} color={i ? gold : blue}/>
    </g>;
  })}</g>;

const Concept: React.FC<{p: number; beat: number; terms: string[]}> = ({p, beat, terms}) =>
  <g>{terms.slice(0,3).map((term,i) => <g key={i}>
    <rect x={122+i*478} y={315-12*(i===beat?Math.sin(Math.PI*p):0)} width="400" height="222" rx="24"
      fill={i===beat?'#1A4963':navy} stroke={i===beat?blue:dim} strokeWidth="4"/>
    <circle cx={322+i*478} cy="369" r="13" fill={i===beat?green:dim}/>
    <Text x={322+i*478} y={459} size={30}>{term}</Text>
    {i<2 && <path d={'M'+(534+i*478)+' 432 h52 l-16 -13 m16 13 l-16 13'}
      stroke={gold} strokeWidth="5" fill="none" strokeLinecap="round" strokeLinejoin="round"/>}
  </g>)}</g>;

const Plan: React.FC<{p: number; beat: number; terms: string[]}> = ({p, beat, terms}) =>
  <g>
    <path d="M355 460 H540 M540 460 Q670 460 720 344 H939 M540 460 Q670 460 720 572 H939"
      fill="none" stroke={dim} strokeWidth="9"/>
    <path d={beat===1?'M355 460 H540 Q670 460 720 344 H939':'M355 460 H540 Q670 460 720 572 H939'}
      fill="none" stroke={beat===1?red:green} strokeWidth="6" strokeDasharray="14 10"/>
    <circle cx={360+p*550} cy={460 + (p>.33 ? (beat===1?-1:1)*Math.min(1,(p-.33)/.32)*113 : 0)}
      r="13" fill={gold} stroke={ink} strokeWidth="2" />
    {[[125,410],[949,294],[949,522]].map(([x,y],i) => <g key={i}>
      <rect x={x} y={y} width={i?505:230} height="100" rx="18" fill={navy} stroke={i===2?green:dim} strokeWidth="3"/>
      <Text x={x+(i?252:115)} y={y+63} size={29}>{terms[i]}</Text>
    </g>)}
  </g>;

const Ball: React.FC<{p: number; beat: number}> = ({p,beat}) =>
  <g>
    <path d="M196 563 H1412" stroke={dim} strokeWidth="8" strokeLinecap="round"/>
    <path d="M292 492 H1270" stroke={gold} strokeDasharray="12 11" strokeWidth="4"/>
    {beat > 0 && <path d="M710 490 Q820 350 950 397" fill="none" stroke={green} strokeWidth="5" strokeDasharray="10 12"/>}
    <g transform={'translate(' + (285 + p * 1030) + ' 516) rotate(' + p * 1080 + ')'}>
      <circle r="42" fill={blue} stroke={ink} strokeWidth="5"/>
      <path d="M-21,-23 L18,-24 31,5 3,26 -26,12Z" fill={navy}/>
    </g>
    {beat!==0 && <rect x="600" y="350" width="411" height="221" rx="18" fill="#264862" stroke="#57829A" strokeWidth="5"/>}
  </g>;

const Game: React.FC<{p: number; beat: number; variant: number}> = ({p,beat,variant}) => {
  const x=260+1080*p;
  const jump=p>.29&&p<.67 ? Math.sin((p-.29)/.38*Math.PI)*132 : 0;
  const y=499-jump+((variant===15 && beat===1 && p>.51 && p<.69)?65:0);
  return <g>
    <path d="M154 557 h493 v96 H154Z M968 557 h487 v96 H968Z" fill="#24455A" stroke={dim} strokeWidth="5"/>
    <path d="M620 514 Q800 265 1000 514" stroke={beat===1?red:green} fill="none" strokeWidth="5" strokeDasharray="12 9"/>
    <path d="M1310 416 v133 m0 -131 l86 28 -86 32" fill="none" stroke={gold} strokeWidth="7"/>
    <circle cx={x} cy={y-26} r="22" fill={blue}/>
    <path d={'M'+x+' '+(y-4)+' v33 m0 -19 l-27 11 m27 -11 l27 -7 m-27 26 l-18 25 m18 -25 l22 21'} stroke={ink} strokeWidth="7" strokeLinecap="round"/>
  </g>;
};

const Road: React.FC<{p: number; beat: number}> = ({p,beat}) =>
  <g>
    <path d="M460 680 L632 265 H968 L1140 680Z" fill={navy} stroke={dim} strokeWidth="5"/>
    <path d="M800 275 V670" stroke={gold} strokeWidth="6" strokeDasharray="20 22"/>
    <g transform={'translate('+(beat===0?690:754)+' '+(294+p*258)+')'}>
      <rect x="-46" y="-45" width="92" height="115" rx="19" fill={red} stroke={ink} strokeWidth="4"/>
      <rect x="-33" y="-23" width="66" height="24" rx="6" fill={navy}/>
    </g>
    <rect x="859" y={565-p*116} width="91" height="111" rx="19" fill={blue} stroke={ink} strokeWidth="4"/>
    {beat>0 && <path d="M905 565 L724 332 M907 565 L1032 342" fill="none" stroke={green} strokeWidth="5" strokeDasharray="11 9"/>}
    {beat===2 && Array.from({length:20},(_,i)=><circle key={i} cx={1070+12*i} cy={324+(i*29)%156} r="4" fill={green}/>)}
  </g>;

export const EditorialScene: React.FC<EditorialProps> = ({kind, variant, heading, beats, terms}) => {
  const frame=useCurrentFrame();
  const {fps,durationInFrames}=useVideoConfig();
  const total=durationInFrames/fps, time=frame/fps;
  const count=total>25?3:total>15?2:1;
  const beat=Math.min(count-1,Math.floor(time/(total/count)));
  const p=interpolate(time,[beat*total/count,(beat+1)*total/count],[0,1],{extrapolateRight:'clamp'});
  return <AbsoluteFill style={{background:'#0C1B2E',overflow:'hidden'}}>
    <svg width="100%" height="100%" viewBox="0 0 1600 900" aria-label={heading}
      style={{fontFamily:'DejaVu Sans, sans-serif'}}>
      <defs>
        <pattern id="dots" width="40" height="40" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="2" fill="#386580" opacity=".34"/></pattern>
        <radialGradient id="spot"><stop stopColor="#1E435D"/><stop offset="1" stopColor="#0C1B2E"/></radialGradient>
      </defs>
      <rect width="1600" height="900" fill="url(#spot)"/>
      <rect width="1600" height="900" fill="url(#dots)"/>
      <Text x={800} y={106} size={45}>{heading}</Text>
      <path d="M680 136 H920" stroke={blue} strokeWidth="4" strokeLinecap="round"/>
      <Text x={800} y={201} fill={gold} size={28}>{beats[beat]}</Text>
      {kind==='cup' && <CupShot p={p} beat={beat} variant={variant}/>}
      {kind==='compare' && <Compare p={p} beat={beat} terms={terms}/>}
      {kind==='concept' && <Concept p={p} beat={beat} terms={terms}/>}
      {kind==='plan' && <Plan p={p} beat={beat} terms={terms}/>}
      {kind==='ball' && <Ball p={p} beat={beat}/>}
      {kind==='game' && <Game p={p} beat={beat} variant={variant}/>}
      {kind==='road' && <Road p={p} beat={beat}/>}
      <path d="M110 739 H1490" stroke={dim} strokeWidth="3"/>
      <path d={'M110 739 h'+1380*frame/durationInFrames} stroke={blue} strokeWidth="3"/>
    </svg>
  </AbsoluteFill>;
};
