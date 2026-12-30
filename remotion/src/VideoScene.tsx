import React from 'react';
import {AbsoluteFill, OffthreadVideo, staticFile, useVideoConfig} from 'remotion';

type VideoProps = {name: string; start: number; sourceName?: string};
export const VideoScene: React.FC<VideoProps> = ({name, start, sourceName = ''}) => {
  const {fps, height} = useVideoConfig();
  return <AbsoluteFill style={{background: '#0B1120'}}>
    <OffthreadVideo src={staticFile(name)} startFrom={Math.round(start * fps)} muted
      style={{width: '100%', height: '100%', objectFit: 'contain'}} />
    {sourceName && <div style={{position: 'absolute', left: '5%', top: '5%',
      maxWidth: '80%', color: '#eaf1fa', font: `400 ${Math.round(height * 0.027)}px DejaVu Sans, sans-serif`,
      background: 'rgba(11,17,32,0.7)', padding: '0.25em 0.5em', borderRadius: 4}}>
      {sourceName}
    </div>}
  </AbsoluteFill>;
};
