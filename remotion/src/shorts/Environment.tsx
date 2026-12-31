import React from 'react';
export function Street({near=false}:{near?:boolean}) {
  if(near) return <g fill="#326B67">
    {[-40,875].map(x=><g key={x} transform={'translate('+x+' 1130)'}>
      {[-55,-18,18,55].map(a=><ellipse key={a} cy="-110" ry="130" rx="33" transform={'rotate('+a+')'}/>)}
    </g>)}
  </g>;
  return <g>
    <path fill="#E8E7DF" d="M-400 910H1300L1650 1190H-700Z"/>
    {[-2,-1,0,1,2,3,4,5,6].map(i=>{
      const h=240+Math.abs(i*73%180);
      return <g key={i} transform={'translate('+i*170+' '+(910-h)+')'}>
        <rect width="157" height={h} rx="9" fill={i%2?'#C1DAD6':'#DCE6EA'}/>
        <path d={'M122 0h35v'+h+'h-35Z'} fill="#405675" opacity=".13"/>
        {[0,1,2,3].map(j=><rect key={j} x={20+55*(j%2)} y={32+80*Math.floor(j/2)}
          width="34" height="50" rx="6" fill={i===j?'#FFDB99':'#F8F7F2'}/>)}
      </g>;
    })}
  </g>;
}
