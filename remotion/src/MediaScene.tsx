import React from 'react';
import {AbsoluteFill, Img, OffthreadVideo, Sequence, staticFile, useVideoConfig} from 'remotion';

export type MediaProps = {name: string; kind: 'image' | 'youtube'; start: number; excerpt: number; title: string; sourceName?: string};

export const MediaScene: React.FC<MediaProps> = ({name, kind, start, excerpt, title, sourceName = ''}) => {
  const {durationInFrames, fps} = useVideoConfig();
  const {height} = useVideoConfig();
  const src = staticFile(name);
  return <AbsoluteFill style={{background: '#0B1120', justifyContent: 'center', alignItems: 'center'}}>
    {kind === 'image' ? <Img src={src} style={{
      position: 'absolute', top: '5%', width: '88%', height: '73%', objectFit: 'contain',
    }} /> : <>
      <div style={{maxWidth: '75%', color: '#eaf1fa', font: '600 ' + Math.round(height * 0.06) + 'px sans-serif',
        textAlign: 'center', overflowWrap: 'anywhere'}}>{title}</div>
      <Sequence durationInFrames={Math.max(1, Math.min(durationInFrames, Math.floor(excerpt * fps)))}>
        <OffthreadVideo src={src} startFrom={Math.round(start * fps)} muted
          style={{width: '100%', height: '100%', objectFit: 'contain', background: '#0B1120'}} />
      </Sequence>
    </>}
    {sourceName && <div style={{position: 'absolute', left: '8%', bottom: '19%',
      maxWidth: '84%', color: '#d8e2ee', font: '400 ' + Math.round(height * 0.027) + 'px DejaVu Sans, sans-serif',
      background: 'rgba(11,17,32,0.85)', padding: '0.25em 0.5em', borderRadius: 4}}>
      {sourceName}
    </div>}
  </AbsoluteFill>;
};
