import React from 'react';
import {useCurrentFrame} from 'remotion';
import {Face,Mood} from './Face';
import {Shadow,Material} from './Lighting';

type Props = {id:string;x:number;y:number;scale?:number;skin?:string;coat?:string;hair?:string;
  hat?:string;scarf?:string;mood?:Mood;gaze?:number;turn?:number;shoulders?:number;
  walk?:number;talk?:boolean;back?:boolean;crop?:boolean;arms?:[number,number];elbows?:[number,number];lean?:number};
export function Character({id,x,y,scale=1,skin='#F1AF82',coat='#00796B',hair='#322B39',
  hat,scarf,mood='calm',gaze=0,turn=0,shoulders=0,walk=0,talk=false,back=false,crop=false,
  arms=[0,0],elbows=[0,0],lean=0}:Props) {
  const f=useCurrentFrame(), step=Math.sin(walk), breath=Math.sin(f*.09)*1.8;
  const cloth='url(#fabric-'+id+')';
  return <g data-object-id={crop?undefined:id} transform={'translate('+x+' '+y+') scale('+scale+')'}>
    <defs><Material id={'fabric-'+id} color={coat}/></defs>
    <Shadow x={0} y={0} r={86}/>
    {[-1,1].map(s=><g key={s} transform={'translate('+s*25+' -119) rotate('+s*step*23+')'}>
      <path stroke="#344563" strokeWidth="39" strokeLinecap="round" d="M0 0v52"/>
      <g transform={'translate(0 52) rotate('+Math.max(0,s*step)*26+')'}>
        <path d="M0 0v53" stroke="#243553" strokeWidth="37" strokeLinecap="round"/>
        <path fill="#15253C" d="M-20 43h36q21 3 19 22h-55Z"/>
      </g>
    </g>)}
    <g transform={'translate('+(shoulders*9)+' '+(-121+breath-5*Math.abs(step))+') rotate('+lean+')'}>
      <path d="M-55 2L-62 -91Q-61 -136 0 -130Q61 -136 62 -91L55 2Q0 17 -55 2" fill={cloth} stroke="#283A55" strokeWidth="3"/>
      {!back&&<path d="M0 -102V3" stroke="#132844" strokeOpacity=".35" strokeWidth="3"/>}
      {[-1,1].map((s,i)=><g key={s} data-object-id={crop?undefined:id+'_arm'+i}
        transform={'translate('+(s*(53-Math.abs(shoulders)*9))+' -98) rotate('+(arms[i]-s*step*20)+')'}>
        <path d="M0 0v53" stroke={coat} strokeWidth="35" strokeLinecap="round"/>
        <g transform={'translate(0 53) rotate('+elbows[i]+')'}>
          <path d="M0 0v48" stroke={coat} strokeWidth="32" strokeLinecap="round"/>
          <path d="M-13 42h26" stroke="#1A2944" strokeOpacity=".3" strokeWidth="6" strokeLinecap="round"/>
          <ellipse cy="62" rx="14" ry="18" fill={skin}/><circle cx={-s*11} cy="57" r="7" fill={skin}/>
        </g>
      </g>)}
      {!back&&<g fill="#132844" opacity=".52">{[-87,-58,-29].map(cy=>
        <circle key={cy} cx="-9" cy={cy} r="3.6"/>)}</g>}
      <rect x="-22" y="-162" width="44" height="49" rx="12" fill={skin}/>
      {scarf&&<path d="M-44 -127Q-6 -104 43 -127M20 -116L32 -50" stroke={scarf} strokeWidth="26" strokeLinecap="round" fill="none"/>}
      <g data-object-id={id+'_head'} transform={'translate('+turn*12+' -182) rotate('+(turn*6)+')'}>
        <ellipse cy="-12" rx="72" ry="71" fill={hair}/>
        {!back&&<>
          <circle cx={-62+turn*8} r="14" fill={skin}/><circle cx={62+turn*8} r="14" fill={skin}/>
          <rect x="-61" y="-57" width="122" height="107" rx="48" fill={skin}/>
          <path fill={hair} d="M-63 -3Q-78 -81 0 -75Q76 -75 63 -4L36 -40Q-3 -20 -28 -34L-38 -24L-43 -38Z"/>
          <Face {...{mood,gaze,turn}} blink={(f+id.length*5)%108<3} talking={talk?Math.abs(Math.sin(f*.53)):0}/>
        </>}
        {hat&&<g fill={hat}><path d="M-70 -37Q-68 -110 0 -102Q68 -105 70 -37Z"/>
          <rect x="-75" y="-55" width="150" height="27" rx="10" stroke="#132844" strokeWidth="3"/>
          {[-40,-20,0,20,40].map(dx=><path key={dx} d={'M'+dx+' -58q0 -20 '+(-dx*.38)+' -32'}
            stroke="#FFFFFF" opacity=".14" strokeWidth="3" fill="none"/>)}</g>}
      </g>
    </g>
  </g>;
}
