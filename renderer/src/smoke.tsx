import React from 'react';
import {AbsoluteFill, Composition, interpolate, registerRoot, useCurrentFrame} from 'remotion';

const Smoke: React.FC = () => {
  const frame = useCurrentFrame();
  const x = interpolate(frame, [0, 29], [80, 500]);
  return <AbsoluteFill style={{background: '#07111F', color: 'white', fontFamily: 'sans-serif', justifyContent: 'center', alignItems: 'center', fontSize: 48}}><div style={{transform: `translateX(${x - 290}px)`}}>HEADLESS OK</div></AbsoluteFill>;
};

const Root: React.FC = () => <Composition id="Smoke" component={Smoke} width={640} height={360} fps={30} durationInFrames={30} />;
registerRoot(Root);

