import React from 'react';
import {AbsoluteFill, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import katex from 'katex';
import 'katex/dist/katex.min.css';

export const Text: React.FC<React.PropsWithChildren<{id?: string; style?: React.CSSProperties}>> = ({
  id,
  style,
  children,
}) => (
  <div
    data-object-id={id}
    style={{fontFamily: 'DejaVu Sans, sans-serif', fontSize: 56, lineHeight: 1.25, ...style}}
  >
    {children}
  </div>
);

export const Formula: React.FC<{id?: string; tex: string; style?: React.CSSProperties}> = ({
  id,
  tex,
  style,
}) => (
  <div
    data-object-id={id}
    style={{fontSize: 56, ...style}}
    dangerouslySetInnerHTML={{__html: katex.renderToString(tex, {throwOnError: true, trust: false})}}
  />
);

export const Panel: React.FC<React.PropsWithChildren<{id?: string; style?: React.CSSProperties}>> = ({
  id,
  style,
  children,
}) => (
  <div data-object-id={id} style={{padding: 32, borderRadius: 24, background: '#182B42', ...style}}>
    {children}
  </div>
);

export type AxioraThemeKey = 'math_logic' | 'psychology_brain' | 'everyday_physics';

export interface ThemePalette {
  readonly center: string;
  readonly edge: string;
  readonly accent: string;
  readonly text: string;
  readonly muted: string;
}

export const THEME_PALETTES: Record<AxioraThemeKey, ThemePalette> = {
  math_logic: {
    center: '#1E293B',
    edge: '#0B1120',
    accent: '#38BDF8',
    text: '#F8FAFC',
    muted: '#94A3B8',
  },
  psychology_brain: {
    center: '#312E81',
    edge: '#100B24',
    accent: '#C084FC',
    text: '#F8FAFC',
    muted: '#A5B4FC',
  },
  everyday_physics: {
    center: '#164E63',
    edge: '#071521',
    accent: '#2DD4BF',
    text: '#F8FAFC',
    muted: '#99F6E4',
  },
};

export interface StageBackgroundProps {
  id?: string;
  theme?: AxioraThemeKey;
  dotOpacity?: number;
  dotSpacing?: number;
  style?: React.CSSProperties;
  children?: React.ReactNode;
}

export const StageBackground: React.FC<StageBackgroundProps> = ({
  id = 'stage_bg',
  theme = 'math_logic',
  dotOpacity = 0.14,
  dotSpacing = 36,
  style,
  children,
}) => {
  const palette = THEME_PALETTES[theme] ?? THEME_PALETTES.math_logic;
  const clampedOpacity = Math.max(0, Math.min(1, dotOpacity));
  const spacing = Math.max(8, dotSpacing);
  return (
    <AbsoluteFill
      data-object-id={id}
      style={{
        width: 900,
        height: 1600,
        background: `radial-gradient(circle at 50% 45%, ${palette.center} 0%, ${palette.edge} 80%)`,
        ...style,
      }}
    >
      {clampedOpacity > 0 ? (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            pointerEvents: 'none',
            backgroundImage: `radial-gradient(circle, rgba(248, 250, 252, ${clampedOpacity}) 1.5px, transparent 1.5px)`,
            backgroundSize: `${spacing}px ${spacing}px`,
          }}
        />
      ) : null}
      {children}
    </AbsoluteFill>
  );
};

export interface HookTitleProps {
  id?: string;
  text?: React.ReactNode;
  top?: number;
  fontSize?: number;
  color?: string;
  backgroundColor?: string;
  endFrame?: number;
  style?: React.CSSProperties;
  children?: React.ReactNode;
}

export const HookTitle: React.FC<HookTitleProps> = ({
  id = 'hook_title',
  text,
  top = 180,
  fontSize = 56,
  color = '#0B1120',
  backgroundColor = '#FACC15',
  endFrame = 90,
  style,
  children,
}) => {
  const frame = useCurrentFrame();
  if (frame < 0 || frame >= endFrame) {
    return null;
  }
  const content = children ?? text;
  const resolvedTop = style?.top ?? top;
  const pillBaseStyle: React.CSSProperties = {
    fontFamily: 'DejaVu Sans, sans-serif',
    fontSize,
    fontWeight: 800,
    lineHeight: 1.15,
    color,
    backgroundColor,
    padding: '16px 32px',
    borderRadius: 999,
    whiteSpace: 'nowrap',
    boxShadow: '0 8px 24px rgba(0, 0, 0, 0.28)',
  };

  if (style?.left !== undefined || style?.right !== undefined) {
    return (
      <div
        data-object-id={id}
        style={{
          position: 'absolute',
          top: resolvedTop,
          ...pillBaseStyle,
          ...style,
        }}
      >
        {content}
      </div>
    );
  }

  const {top: _ignoredTop, position: _ignoredPosition, ...pillOverrides} = style ?? {};
  return (
    <div
      style={{
        position: 'absolute',
        left: 56,
        width: 724,
        top: resolvedTop,
        display: 'flex',
        justifyContent: 'center',
        pointerEvents: 'none',
      }}
    >
      <div
        data-object-id={id}
        style={{
          ...pillBaseStyle,
          ...pillOverrides,
        }}
      >
        {content}
      </div>
    </div>
  );
};

export interface HeroSpringProps {
  id?: string;
  from?: number;
  durationFrames?: number;
  style?: React.CSSProperties;
  children?: React.ReactNode;
}

export const HeroSpring: React.FC<HeroSpringProps> = ({
  id = 'hero',
  from = 0.85,
  durationFrames = 12,
  style,
  children,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const progress =
    frame >= durationFrames
      ? 1
      : spring({
          frame,
          fps,
          durationInFrames: durationFrames,
          config: {damping: 200},
        });
  const scale = from + (1 - from) * progress;
  const baseTransform = style?.transform ? `${style.transform} ` : '';
  return (
    <div
      data-object-id={id}
      style={{
        opacity: 1,
        transformOrigin: 'center center',
        ...style,
        transform: `${baseTransform}scale(${scale})`,
      }}
    >
      {children}
    </div>
  );
};

export interface CitationBadgeProps {
  id?: string;
  author: string;
  year: string | number;
  source: string;
  startFrame?: number;
  durationFrames?: number;
  style?: React.CSSProperties;
}

export const CitationBadge: React.FC<CitationBadgeProps> = ({
  id = 'citation_badge',
  author,
  year,
  source,
  startFrame = 0,
  durationFrames = 75,
  style,
}) => {
  const frame = useCurrentFrame();
  if (frame < startFrame || frame >= startFrame + durationFrames) {
    return null;
  }
  const hasVertical = style?.top !== undefined || style?.bottom !== undefined;
  const hasHorizontal = style?.left !== undefined || style?.right !== undefined;
  return (
    <div
      data-object-id={id}
      style={{
        position: 'absolute',
        ...(hasVertical ? {} : {bottom: 365}),
        ...(hasHorizontal ? {} : {left: 56}),
        maxWidth: 724,
        boxSizing: 'border-box',
        padding: '12px 20px',
        borderRadius: 14,
        backgroundColor: 'rgba(15, 23, 42, 0.88)',
        border: '1px solid rgba(148, 163, 184, 0.38)',
        color: '#E2E8F0',
        fontFamily: 'DejaVu Sans, sans-serif',
        fontSize: 26,
        fontWeight: 600,
        lineHeight: 1.3,
        boxShadow: '0 6px 18px rgba(0, 0, 0, 0.25)',
        opacity: 1,
        ...style,
      }}
    >
      {`Nguồn: ${author} (${year}) · ${source}`}
    </div>
  );
};
