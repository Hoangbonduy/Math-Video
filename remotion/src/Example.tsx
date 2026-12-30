import React from 'react';
import {AbsoluteFill, useCurrentFrame, interpolate} from 'remotion';
import {Text, Formula} from './kit';
export const GeneratedScene = () => {
 const frame=useCurrentFrame();
 const x=interpolate(frame,[0,29],[220,620],{extrapolateRight:'clamp'});
 return <AbsoluteFill style={{backgroundColor:'#0B1120',color:'#F4F7FC',padding:'60px 120px 60px 60px'}}>
  <Text id="title" style={{marginTop:120}}>Chuyển động</Text>
  <Formula id="formula" tex={'x(t) = x_0 + vt'} style={{marginTop:80}}/>
  <svg width="720" height="400" style={{marginTop:100}}><circle data-object-id="point" cx={x} cy={200} r={32} fill="#56DFC5"/></svg>
 </AbsoluteFill>;
};
