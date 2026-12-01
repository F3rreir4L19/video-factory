import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';

export type WordTiming = {
  text: string;
  normalized: string;
  source_index: number;
  scene_index: number;
  start: number;
  end: number;
  confidence: number | null;
  group_index: number;
};

const fonts = 'Inter, DejaVu Sans, Liberation Sans, sans-serif';

const shell: React.CSSProperties = {
  position: 'absolute',
  left: 70,
  right: 70,
  bottom: 104,
  maxHeight: 286,
  overflow: 'hidden',
};

export const SceneCaption: React.FC<{
  text: string;
  accent: string;
  sceneIndex: number;
  sceneStartFrame: number;
  sceneDurationFrames: number;
  wordTimings?: WordTiming[];
}> = ({text, accent, sceneIndex, sceneStartFrame, sceneDurationFrames, wordTimings}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const fadeInEnd = Math.min(18, Math.floor(sceneDurationFrames / 4));
  const fadeOutStart = Math.max(fadeInEnd + 1, sceneDurationFrames - 20);
  const opacity = interpolate(frame, [5, fadeInEnd, fadeOutStart, sceneDurationFrames - 2], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const sceneWords = (wordTimings ?? []).filter((word) => word.scene_index === sceneIndex);
  const absoluteSeconds = (sceneStartFrame + frame) / fps;

  if (sceneWords.length === 0) {
    return (
      <div style={{...shell, opacity}}>
        <div style={{height: 5, width: 82, borderRadius: 5, background: accent, margin: '0 auto 22px'}} />
        <div style={{fontFamily: fonts, fontSize: 45, lineHeight: 1.28, fontWeight: 650, textAlign: 'center', color: '#F7FAFC', background: 'rgba(1, 7, 16, 0.84)', border: '1px solid rgba(255,255,255,0.13)', borderRadius: 30, padding: '26px 34px 30px', boxShadow: '0 18px 54px rgba(0,0,0,0.35)'}}>
          {text}
        </div>
      </div>
    );
  }

  const captionVisible = absoluteSeconds >= sceneWords[0].start - 0.05
    && absoluteSeconds <= sceneWords[sceneWords.length - 1].end + 0.12;
  const timedOpacity = interpolate(
    frame,
    [0, Math.min(5, sceneDurationFrames / 3), Math.max(6, sceneDurationFrames - 5), sceneDurationFrames],
    [0, 1, 1, 0],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
  );
  const activeWord = sceneWords.find(
    (word) => absoluteSeconds >= word.start && absoluteSeconds < word.end,
  );
  const startedWords = sceneWords.filter((word) => word.start <= absoluteSeconds);
  const visibleGroup = activeWord?.group_index ??
    (startedWords.length > 0 ? startedWords[startedWords.length - 1].group_index : sceneWords[0].group_index);
  const visibleWords = sceneWords.filter((word) => word.group_index === visibleGroup);

  return (
    <div style={{...shell, opacity: captionVisible ? timedOpacity : 0}}>
      <div style={{height: 5, width: 82, borderRadius: 5, background: accent, margin: '0 auto 18px'}} />
      <div
        style={{
          minHeight: 112,
          maxHeight: 226,
          overflow: 'hidden',
          display: 'flex',
          flexWrap: 'wrap',
          alignContent: 'center',
          alignItems: 'center',
          justifyContent: 'center',
          columnGap: 13,
          rowGap: 10,
          fontFamily: fonts,
          fontSize: 44,
          lineHeight: 1.16,
          fontWeight: 720,
          textAlign: 'center',
          color: '#F7FAFC',
          background: 'rgba(1, 7, 16, 0.88)',
          border: '1px solid rgba(255,255,255,0.15)',
          borderRadius: 30,
          padding: '24px 30px 26px',
          boxShadow: '0 18px 54px rgba(0,0,0,0.38)',
        }}
      >
        {visibleWords.map((word) => {
          const active = activeWord === word;
          const spoken = absoluteSeconds >= word.end;
          return (
            <span
              key={`${word.scene_index}-${word.source_index}`}
              style={{
                display: 'inline-block',
                whiteSpace: 'nowrap',
                padding: '5px 8px 7px',
                borderRadius: 10,
                color: active ? '#06121C' : '#F7FAFC',
                background: active ? accent : 'transparent',
                opacity: spoken && !active ? 0.72 : 1,
                boxShadow: active ? `0 0 24px ${accent}66` : 'none',
                transform: active ? 'scale(1.04)' : 'scale(1)',
              }}
            >
              {word.text}
            </span>
          );
        })}
      </div>
    </div>
  );
};
