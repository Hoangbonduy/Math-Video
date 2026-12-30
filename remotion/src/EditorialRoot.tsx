import React from 'react';
import {Composition, registerRoot} from 'remotion';
import {EditorialScene, EditorialProps} from './EditorialScene';

type Props = EditorialProps & {renderWidth: number; renderHeight: number; frames: number; renderFps: number};

const defaults: Props = {
  kind: 'concept', variant: 0, heading: 'Axiora', beats: [''], terms: [],
  renderWidth: 640, renderHeight: 360, frames: 30, renderFps: 30,
};

const Scene: React.FC<Props> = (props) => <EditorialScene {...props} />;

const Root: React.FC = () => <Composition id="GeneratedScene" component={Scene}
  width={640} height={360} durationInFrames={30} fps={30} defaultProps={defaults}
  calculateMetadata={({props}) => ({
    width: props.renderWidth, height: props.renderHeight, fps: props.renderFps, durationInFrames: props.frames,
  })} />;

registerRoot(Root);
