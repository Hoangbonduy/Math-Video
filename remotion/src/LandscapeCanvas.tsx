import React, {useLayoutEffect, useRef} from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';

export const LandscapeCanvas: React.FC<{Scene: React.ComponentType}> = ({Scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const canvas = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const root = canvas.current!;
    const origin = root.getBoundingClientRect();
    const issues = [];
    const objects: Record<string, {box: number[]}> = {};
    const text: {id: string; node: HTMLElement; box: number[]}[] = [];
    for (const el of Array.from(root.querySelectorAll<HTMLElement>('[data-object-id]'))) {
      let visible = true;
      for (let p: HTMLElement | null = el; p && p !== root; p = p.parentElement) {
        const style = getComputedStyle(p);
        if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) < .05) visible = false;
      }
      const base = el.getBoundingClientRect();
      if (!visible || !base.width || !base.height) continue;
      const id = el.dataset.objectId!;
      const isText = !el.childElementCount && Boolean(el.textContent?.trim());
      const range = document.createRange();
      range.selectNodeContents(el);
      const ink = isText ? range.getBoundingClientRect() : base;
      const l = (Math.min(base.left, ink.left) - origin.left) / origin.width * 1600;
      const r = (Math.max(base.right, ink.right) - origin.left) / origin.width * 1600;
      const t = (Math.min(base.top, ink.top) - origin.top) / origin.height * 900;
      const b = (Math.max(base.bottom, ink.bottom) - origin.top) / origin.height * 900;
      objects[id] = {box: [l / 100 - 8, r / 100 - 8, 4.5 - b / 100, 4.5 - t / 100]};
      if (l < -1 || r > 1601 || t < -1 || b > 901 || (isText && (l < 79 || r > 1521 || t < 44 || b > 766))) {
        issues.push({category: 'layout', time: frame / fps, object_ids: [id],
          problem: isText ? 'Text violates safe margins' : 'Object extends beyond frame',
          fix: 'Keep text inside x=80..1520 and y=45..765 and objects within the 1600x900 canvas'});
      }
      if (isText) text.push({id, node: el, box: [l, r, t, b]});
    }
    for (const [index, a] of text.entries()) for (const b of text.slice(index + 1)) {
      if (a.node.contains(b.node) || b.node.contains(a.node)) continue;
      if (Math.min(a.box[1], b.box[1]) - Math.max(a.box[0], b.box[0]) > 4 &&
          Math.min(a.box[3], b.box[3]) - Math.max(a.box[2], b.box[2]) > 4) {
        issues.push({category: 'layout', time: frame / fps, object_ids: [a.id, b.id],
          problem: 'Text overlap between ' + a.id + ' and ' + b.id, fix: 'Separate the text blocks'});
      }
    }
    console.log('MATH_VIDEO_LAYOUT:' + JSON.stringify({frame, objects, issues}));
  }, [frame, width, height, fps]);
  return <AbsoluteFill style={{backgroundColor: '#0B1120', overflow: 'hidden', fontFamily: 'DejaVu Sans, sans-serif'}}>
    <div ref={canvas} style={{width: 1600, height: 900, position: 'absolute',
      transform: 'scale(' + (width / 1600) + ',' + (height / 900) + ')', transformOrigin: 'top left'}}>
      <Scene />
    </div>
  </AbsoluteFill>;
};
