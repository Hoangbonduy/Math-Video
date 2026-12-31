import React from 'react';
export const Shadow = ({x,y,r,lift=0}:{x:number;y:number;r:number;lift?:number}) =>
  <ellipse cx={x+lift*.25} cy={y} rx={r+lift*.15} ry={r*.15}
    fill="#193855" opacity={.19/(1+lift/80)}/>;
export const Material = ({id,color}:{id:string;color:string}) =>
  <linearGradient id={id} x1="0" x2="1" y1="0" y2="1">
    <stop stopColor={color}/><stop offset=".54" stopColor={color}/>
    <stop offset="1" stopColor="#233651"/>
  </linearGradient>;
