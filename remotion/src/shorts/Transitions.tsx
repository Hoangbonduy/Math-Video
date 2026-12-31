import React from 'react';
import {useCurrentFrame} from 'remotion';
export function Shot({start,end,children}:{start:number;end:number;children:React.ReactNode}) {
  const f=useCurrentFrame();
  return f>=start&&f<end?<>{children}</>:null;
}
