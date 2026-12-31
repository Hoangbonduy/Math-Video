import React from 'react';
import {useCurrentFrame,useVideoConfig} from 'remotion';
import {draw} from './motion.mjs';

export function RigStage({clip}) {
  const frame=useCurrentFrame();
  const {durationInFrames}=useVideoConfig();
  const {svg,issues,feet}=draw(clip,frame,durationInFrames);
  console.log('AX_RIG:'+JSON.stringify({frame,issues,feet}));
  return <svg style={{position:'absolute',inset:0}} viewBox="0 0 900 1600" width={900} height={1600}
    dangerouslySetInnerHTML={{__html:svg}}/>;
}