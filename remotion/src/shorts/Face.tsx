import React from 'react';
export type Mood='calm'|'joy'|'surprise'|'doubt'|'confused'|'focus'|'aha';
export function Face({mood,gaze,blink,talking,turn}:{mood:Mood;gaze:number;blink:boolean;talking:number;turn:number}) {
  const raised=mood==='surprise'||mood==='aha';
  const smile=mood==='joy'||mood==='aha';
  return <g transform={'translate('+turn*21+' 0) scale('+(1-Math.abs(turn)*.22)+' 1)'}>
    {[-1,1].map(side=><g key={side} transform={'translate('+22*side+' 0)'}>
      <ellipse cy="16" rx="11" ry="5" fill="#DA6655" opacity=".32"/>
      <path d="M-11 -14Q0 -19 11 -14" fill="none" stroke="#332635" strokeWidth="5" strokeLinecap="round"
        transform={'translate(0 '+(raised?-9:mood==='doubt'&&side===1?-7:0)+') rotate('+(mood==='focus'?-side*22:mood==='confused'?side*20:0)+')'}/>
      <g transform={'scale(1 '+(blink?.09:raised?1.3:1)+')'}>
        <ellipse rx="12" ry="10" fill="white"/>
        <circle cx={5*gaze} r="7" fill="#1B273F"/><circle cx={5*gaze-2} cy="-3" r="2.4" fill="white"/>
      </g>
    </g>)}
    <path d="M0 4l-3 8h6" stroke="#AC583F" strokeWidth="2.5" strokeLinecap="round" fill="none"/>
    {raised||talking>.1?<ellipse cy="25" rx="8" ry={raised?9:2+talking*7} fill="#67293A"/>:
      <path d={smile?'M-14 21Q0 37 14 21':mood==='confused'?'M-10 27Q0 20 10 27':'M-8 24Q0 26 8 23'} stroke="#722E38" strokeWidth="4" strokeLinecap="round" fill="none"/>}
  </g>;
}
