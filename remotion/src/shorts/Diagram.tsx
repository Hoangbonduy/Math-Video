import React from 'react';
import {palette} from './Theme';
export const Measure=({id,x,y,width}:{id:string;x:number;y:number;width:number})=>
  <g transform={'translate('+x+' '+y+')'} fill={palette.ink}>
    <path d={'M0 -8v16M0 0h'+width+'m0 -8v16'} stroke={palette.teal} strokeWidth="4"/>
    <text data-object-id={id} x={width/2} y="42" textAnchor="middle" fontSize="30">{width} px</text>
  </g>;
