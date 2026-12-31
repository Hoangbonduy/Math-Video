import React from 'react';
import * as Base from '../kit';
import {palette} from './Theme';
export {palette};
export {Text,Formula,HeroSpring} from '../kit';
export * from './Motion';
export * from './Lighting';
export * from './Camera';
export * from './Character';
export * from './Face';
export * from './Environment';
export * from './Transitions';
export * from './Diagram';
export const StageBackground=(p:Base.StageBackgroundProps)=>
  <Base.StageBackground {...p} dotOpacity={0} style={{...p.style,background:palette.paper,color:palette.ink}}/>;
export const Panel=(p:React.ComponentProps<typeof Base.Panel>)=>
  <Base.Panel {...p} style={{background:palette.tint,color:palette.ink,...p.style}}/>;
export const HookTitle=(p:Base.HookTitleProps)=>
  <Base.HookTitle {...p} color={palette.ink} backgroundColor={palette.paper} style={{...p.style,boxShadow:'none'}}/>;
export const CitationBadge=(p:Base.CitationBadgeProps)=>
  <Base.CitationBadge {...p} style={{bottom:452,backgroundColor:palette.paper,color:palette.muted,...p.style}}/>;
