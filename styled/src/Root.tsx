import React from 'react';
import {Composition} from 'remotion';
import {DemoSaaS} from './DemoSaaS';
import {FPS, TOTAL_FRAMES} from './timeline';

export const Root: React.FC = () => (
	<Composition id="DemoSaaS" component={DemoSaaS} durationInFrames={TOTAL_FRAMES} fps={FPS} width={1920} height={1080} />
);
