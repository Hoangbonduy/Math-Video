import React from 'react';
type Layer = React.ReactNode;
export function Camera({x=0,y=0,zoom=1,back,front,children,locked=false}:{
  x?:number;y?:number;zoom?:number;back?:Layer;front?:Layer;children?:Layer;locked?:boolean;
}) {
  return <svg width="900" height="1600" viewBox="0 0 900 1600" style={{position:'absolute',inset:0}}>
    {[back,children,front].map((layer,i)=>{
      const depth=locked?0:[.36,1,1.45][i];
      return <g key={i} transform={'translate(450 800) scale('+(1+(zoom-1)*depth)+') translate('+(-450-x*depth)+' '+(-800-y*depth)+')'}>{layer}</g>;
    })}
  </svg>;
}
