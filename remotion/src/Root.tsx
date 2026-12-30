import React, {useLayoutEffect, useRef} from 'react';
import {AbsoluteFill, Composition, useCurrentFrame, useVideoConfig} from 'remotion';
import {GeneratedScene} from './Example';

function effectiveOpacity(el: Element, root: HTMLElement): number {
  let cur: Element | null = el;
  let opacity = 1;
  while (cur) {
    const style = getComputedStyle(cur);
    if (style.display === 'none' || style.visibility === 'hidden') return 0;
    const op = Number(style.opacity);
    opacity *= Number.isFinite(op) ? op : 1;
    if (opacity <= 0) return 0;
    if (cur === root) break;
    cur = cur.parentElement;
  }
  return opacity;
}

type TextualItem = {
  id: string;
  el: HTMLElement;
  l: number;
  r: number;
  t: number;
  b: number;
  outOfFrame: boolean;
  opacity: number;
};

export const SceneCanvas: React.FC<{Scene: React.ComponentType}> = ({Scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps: rawFps} = useVideoConfig();
  const fps = rawFps || 30;
  const canvas = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const root = canvas.current!;
    const origin = root.getBoundingClientRect();
    const scaleX = 900 / origin.width;
    const scaleY = 1600 / origin.height;
    const time = frame / fps;
    const objects: Record<string, unknown> = {};
    const issues: unknown[] = [];
    const textual: TextualItem[] = [];

    const taggedElements = document.querySelectorAll<HTMLElement>('[data-object-id]');
    taggedElements.forEach((el) => {
      let rect = el.getBoundingClientRect();
      // A collapsed text box can still paint overflowing glyphs. Include that ink
      // when measuring plain labels instead of dropping zero-width containers.
      if (el.childElementCount === 0 && el.textContent?.trim()) {
        const range = document.createRange();
        range.selectNodeContents(el);
        const text = range.getBoundingClientRect();
        const left = Math.min(rect.left, text.left);
        const right = Math.max(rect.right, text.right);
        const top = Math.min(rect.top, text.top);
        const bottom = Math.max(rect.bottom, text.bottom);
        rect = {left, right, top, bottom, width: right - left, height: bottom - top} as DOMRect;
      }
      const opacity = effectiveOpacity(el, root);
      if (opacity <= 0.05 || !rect.width || !rect.height) return;

      const id = el.getAttribute('data-object-id')!;
      const left = rect.left - origin.left;
      const right = rect.right - origin.left;
      const top = rect.top - origin.top;
      const bottom = rect.bottom - origin.top;
      const box = [
        (left / origin.width) * 9 - 4.5,
        (right / origin.width) * 9 - 4.5,
        8 - (bottom / origin.height) * 16,
        8 - (top / origin.height) * 16,
      ];
      objects[id] = {box};

      const l = left * scaleX;
      const r = right * scaleX;
      const t = top * scaleY;
      const b = bottom * scaleY;
      const outOfFrame =
        left < -0.5 || top < -0.5 || right > origin.width + 0.5 || bottom > origin.height + 0.5;
      if (outOfFrame && opacity >= 0.35) {
        issues.push({
          category: 'layout',
          time,
          object_ids: [id],
          problem: 'Visible object extends beyond frame',
          fix: 'Move or resize the object inside the canvas',
        });
      }

      const tag = el.tagName.toLowerCase();
      const isTextual =
        el.classList.contains('katex') ||
        Boolean(el.firstElementChild?.classList.contains('katex')) ||
        tag === 'text' ||
        tag === 'tspan' ||
        (el.childElementCount === 0 && Boolean(el.textContent?.trim()));
      if (isTextual) {
        textual.push({id, el, l, r, t, b, outOfFrame, opacity});
      }
    });

    // 1) Text/Formula overlap check
    for (let i = 0; i < textual.length; i++) {
      const A = textual[i];
      for (let j = i + 1; j < textual.length; j++) {
        const B = textual[j];
        if (A.id === B.id || A.el.contains(B.el) || B.el.contains(A.el)) continue;
        if (A.opacity < 0.35 || B.opacity < 0.35) continue;
        const ovW = Math.min(A.r, B.r) - Math.max(A.l, B.l);
        const ovH = Math.min(A.b, B.b) - Math.max(A.t, B.t);
        if (ovW > 4 && ovH > 4) {
          issues.push({
            category: 'layout',
            time,
            object_ids: [A.id, B.id],
            problem: `Text overlap between ${A.id} (y=${Math.round(A.t)}..${Math.round(A.b)}) and ${B.id} (y=${Math.round(B.t)}..${Math.round(B.b)}), overlapping ${Math.round(ovW)}x${Math.round(ovH)}px`,
            fix: 'Stack text blocks in a flex column with gap >= 20 or adjust positions/timings so they do not overlap',
          });
        }
      }
    }

    // 2) Text clipping / container overflow check
    for (const item of textual) {
      const {id, el, l, r, t, b} = item;
      const tag = el.tagName.toLowerCase();
      const isSvgText = tag === 'text' || tag === 'tspan';
      const isKatex =
        el.classList.contains('katex') || Boolean(el.firstElementChild?.classList.contains('katex'));
      let clipped = false;
      if (!isSvgText && el.clientWidth > 0 && el.clientHeight > 0) {
        const selfSt = getComputedStyle(el);
        const selfClipY =
          selfSt.overflow === 'hidden' ||
          selfSt.overflow === 'clip' ||
          selfSt.overflowY === 'hidden' ||
          selfSt.overflowY === 'clip';
        if (
          el.scrollWidth > el.clientWidth + 2 ||
          ((!isKatex || selfClipY) && el.scrollHeight > el.clientHeight + 2)
        ) {
          clipped = true;
        }
      }
      if (!clipped) {
        let cur: HTMLElement | null = el.parentElement;
        while (cur && cur !== root) {
          const st = getComputedStyle(cur);
          const clipX =
            st.overflow === 'hidden' ||
            st.overflow === 'clip' ||
            st.overflowX === 'hidden' ||
            st.overflowX === 'clip';
          const clipY =
            st.overflow === 'hidden' ||
            st.overflow === 'clip' ||
            st.overflowY === 'hidden' ||
            st.overflowY === 'clip';
          if (clipX || clipY) {
            const cRect = cur.getBoundingClientRect();
            const cl = (cRect.left - origin.left) * scaleX;
            const cr = (cRect.right - origin.left) * scaleX;
            const ct = (cRect.top - origin.top) * scaleY;
            const cb = (cRect.bottom - origin.top) * scaleY;
            if ((clipX && (l < cl - 2 || r > cr + 2)) || (clipY && (t < ct - 2 || b > cb + 2))) {
              clipped = true;
              break;
            }
          }
          cur = cur.parentElement;
        }
      }
      if (clipped) {
        issues.push({
          category: 'layout',
          time,
          object_ids: [id],
          problem: `Text ${id} is clipped or overflows its container`,
          fix: 'Widen the container, allow wrapping, or reduce text/font width so glyphs are not clipped',
        });
      }
    }

    // 3) Safe-margin check for text (Shorts 900x1600 safe zone: x=55..783, y=55..1250)
    for (const item of textual) {
      if (item.outOfFrame) continue;
      const {id, l, r, t, b} = item;
      if (l < 54.5 || r > 783.5 || t < 54.5 || b > 1250.5) {
        issues.push({
          category: 'layout',
          time,
          object_ids: [id],
          problem: `Text ${id} violates safe margins (box x=${Math.round(l)}..${Math.round(r)}, y=${Math.round(t)}..${Math.round(b)}; safe x=55..783, y=55..1250)`,
          fix: 'Keep text inside Shorts safe margins x=55..783 and y=55..1250 (>=55px left/top, >=117px right, >=350px bottom) on the 900x1600 canvas',
        });
      }
    }

    // 4) Frame-0 visibility check (detect accidental frame-0 fade-in from opacity 0)
    const isBgId = (oid: string) => /^(?:stage|bg|background|grid|backdrop)(?:_|$)/i.test(oid);
    const isTitleId = (oid: string) => /^hook_title$/i.test(oid);
    const visibleContentIds = Object.keys(objects).filter((oid) => !isBgId(oid) && !isTitleId(oid));
    if (frame === 0 && taggedElements.length > 0) {
      const hiddenContentIds: string[] = [];
      taggedElements.forEach((el) => {
        const oid = el.getAttribute('data-object-id');
        if (!oid || isBgId(oid)) return;
        const rect = el.getBoundingClientRect();
        if (effectiveOpacity(el, root) <= 0.05 || !rect.width || !rect.height) {
          if (!hiddenContentIds.includes(oid)) hiddenContentIds.push(oid);
        }
      });
      if (Object.keys(objects).length === 0 || visibleContentIds.length === 0 || hiddenContentIds.includes('hero')) {
        const missingTrackingOnly = visibleContentIds.length === 0 && hiddenContentIds.length === 0;
        const problemIds = hiddenContentIds.length ? hiddenContentIds : [
          ...new Set(
            Array.from(taggedElements)
              .map((el) => el.getAttribute('data-object-id'))
              .filter((oid): oid is string => Boolean(oid)),
          ),
        ];
        issues.push({
          category: 'layout',
          time,
          object_ids: problemIds,
          problem: missingTrackingOnly
            ? 'No visible content has data-object-id tracking at frame 0'
            : 'Frame 0 has hidden hero/subject objects (possible accidental fade-in from opacity 0)',
          fix: missingTrackingOnly
            ? 'Use id="..." on ./kit components (HeroSpring, Panel, Text) and data-object-id="..." (NOT HTML/SVG id="...") on custom SVG/HTML elements'
            : 'Keep main visuals and hero subject visible with opacity: 1 at frame 0 and animate scale with HeroSpring instead of fading in from 0',
        });
      }
    }

    // 5) HookTitle dismissal check (must hide at frame >= 90)
    if (frame >= 90 && Object.prototype.hasOwnProperty.call(objects, 'hook_title')) {
      issues.push({
        category: 'layout',
        time,
        object_ids: ['hook_title'],
        problem: 'HookTitle remains visible at frame >= 90 (past 3.0s)',
        fix: 'Use HookTitle with default endFrame=90 so it disappears completely at frame >= 90 without shifting layout',
      });
    }

    console.log('MATH_VIDEO_LAYOUT:' + JSON.stringify({frame, objects, issues}));
  }, [frame, width, height, fps]);

  return (
    <AbsoluteFill style={{backgroundColor: '#0B1120', overflow: 'hidden', fontFamily: 'DejaVu Sans, sans-serif'}}>
      <div
        ref={canvas}
        style={{
          width: 900,
          height: 1600,
          position: 'absolute',
          transform: `scale(${width / 900},${height / 1600})`,
          transformOrigin: 'top left',
        }}
      >
        <Scene />
      </div>
    </AbsoluteFill>
  );
};

export const RemotionRoot = () => (
  <Composition
    id="GeneratedScene"
    component={() => <SceneCanvas Scene={GeneratedScene} />}
    durationInFrames={30}
    fps={30}
    width={360}
    height={640}
  />
);
