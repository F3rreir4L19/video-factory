import React from 'react';
import {Audio} from '@remotion/media';
import {
  AbsoluteFill,
  Easing,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';

type TemplateName = 'title_card' | 'pan_zoom' | 'callout';
type VisualPreset = 'midnight_cyan' | 'paper_map' | 'signal_violet';

type Scene = {
  template: TemplateName;
  visual_preset: VisualPreset;
  duration_seconds: 8;
  title: string;
  subtitle: string;
  narration: string;
  accent: string;
};

export type VideoFactoryProps = {
  schema_version: '1.0';
  video: {width: 1080; height: 1920; fps: 30; duration_seconds: 24; background: string};
  voice: {provider: 'espeak-ng'; language: 'pt-BR'; preset: 'pt-br-default'; speed: number};
  scenes: [Scene, Scene, Scene] | Scene[];
  audioFile: string;
};

const fonts = 'Inter, DejaVu Sans, Liberation Sans, sans-serif';

const Caption: React.FC<{text: string; accent: string}> = ({text, accent}) => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [5, 18, 220, 238], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <div style={{position: 'absolute', left: 70, right: 70, bottom: 104, opacity}}>
      <div style={{height: 5, width: 82, borderRadius: 5, background: accent, margin: '0 auto 22px'}} />
      <div style={{fontFamily: fonts, fontSize: 45, lineHeight: 1.28, fontWeight: 650, textAlign: 'center', color: '#F7FAFC', background: 'rgba(1, 7, 16, 0.84)', border: '1px solid rgba(255,255,255,0.13)', borderRadius: 30, padding: '26px 34px 30px', boxShadow: '0 18px 54px rgba(0,0,0,0.35)'}}>
        {text}
      </div>
    </div>
  );
};

const Header: React.FC<{index: number; accent: string}> = ({index, accent}) => (
  <div style={{position: 'absolute', top: 66, left: 68, right: 68, display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontFamily: fonts, color: '#DCE9F3', fontSize: 23, letterSpacing: 3, textTransform: 'uppercase'}}>
    <span>Video Factory · Local</span>
    <span style={{color: accent, fontWeight: 800}}>0{index + 1} / 03</span>
  </div>
);

const TitleCard: React.FC<{scene: Scene}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const entrance = spring({frame, fps, config: {damping: 18, stiffness: 85}});
  const line = interpolate(frame, [10, 90], [0, 1], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{background: 'radial-gradient(circle at 74% 25%, #133854 0%, #07111F 48%, #030812 100%)', overflow: 'hidden'}}>
      <Header index={0} accent={scene.accent} />
      {[0, 1, 2].map((ring) => (
        <div key={ring} style={{position: 'absolute', width: 650 + ring * 180, height: 650 + ring * 180, right: -240 - ring * 80, top: 170 - ring * 80, border: `2px solid rgba(53,212,255,${0.18 - ring * 0.04})`, borderRadius: '50%', transform: `scale(${0.92 + line * 0.08})`}} />
      ))}
      <div style={{position: 'absolute', left: 72, right: 72, top: 420, transform: `translateY(${(1 - entrance) * 90}px)`, opacity: entrance}}>
        <div style={{fontFamily: fonts, color: scene.accent, fontSize: 27, fontWeight: 800, letterSpacing: 7, textTransform: 'uppercase', marginBottom: 36}}>Prova ponta a ponta</div>
        <h1 style={{fontFamily: fonts, color: '#F8FBFF', fontSize: 108, lineHeight: 0.98, letterSpacing: -5, margin: 0, maxWidth: 880}}>{scene.title}</h1>
        <div style={{height: 8, width: `${line * 390}px`, marginTop: 50, borderRadius: 8, background: scene.accent, boxShadow: `0 0 40px ${scene.accent}`}} />
        <p style={{fontFamily: fonts, color: '#AFC4D6', fontSize: 43, lineHeight: 1.35, marginTop: 42, maxWidth: 820}}>{scene.subtitle}</p>
      </div>
      <Caption text={scene.narration} accent={scene.accent} />
    </AbsoluteFill>
  );
};

const PanZoom: React.FC<{scene: Scene}> = ({scene}) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, 239], [0, 1], {easing: Easing.inOut(Easing.cubic)});
  const scale = 1.06 + progress * 0.12;
  const points = [
    [130, 310], [660, 270], [390, 690], [810, 860], [190, 1050], [720, 1260],
  ];
  return (
    <AbsoluteFill style={{background: '#E8E0CF', overflow: 'hidden'}}>
      <div style={{position: 'absolute', inset: -120, transform: `translate(${-38 * progress}px, ${-58 * progress}px) scale(${scale})`, backgroundImage: 'linear-gradient(rgba(23,43,55,.10) 2px, transparent 2px), linear-gradient(90deg, rgba(23,43,55,.10) 2px, transparent 2px)', backgroundSize: '92px 92px'}}>
        <svg width="1300" height="2000" viewBox="0 0 1080 1800" style={{position: 'absolute', inset: 0}}>
          <path d="M130 310 C310 180, 480 430, 660 270 S790 650, 390 690 S590 940, 810 860 S580 1220, 190 1050 S430 1270, 720 1260" fill="none" stroke="#183447" strokeWidth="15" strokeLinecap="round" strokeDasharray="24 28" />
          {points.map(([x, y], index) => <circle key={index} cx={x} cy={y} r={index === 2 ? 42 : 28} fill={index === 2 ? scene.accent : '#183447'} stroke="#F7F1E4" strokeWidth="10" />)}
        </svg>
      </div>
      <div style={{position: 'absolute', inset: 0, background: 'linear-gradient(180deg, rgba(8,21,31,.74) 0%, rgba(8,21,31,.08) 24%, rgba(8,21,31,.08) 66%, rgba(8,21,31,.72) 100%)'}} />
      <Header index={1} accent={scene.accent} />
      <div style={{position: 'absolute', left: 70, top: 220, width: 790, padding: '38px 44px', borderRadius: 30, background: 'rgba(250,247,238,.92)', boxShadow: '0 30px 90px rgba(7,17,31,.22)'}}>
        <div style={{fontFamily: fonts, color: '#183447', fontSize: 76, fontWeight: 850, lineHeight: 1.02, letterSpacing: -3}}>{scene.title}</div>
        <div style={{fontFamily: fonts, color: '#435B68', fontSize: 34, lineHeight: 1.35, marginTop: 22}}>{scene.subtitle}</div>
      </div>
      <Caption text={scene.narration} accent={scene.accent} />
    </AbsoluteFill>
  );
};

const Callout: React.FC<{scene: Scene}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const pulse = 0.96 + 0.04 * Math.sin(frame / 13);
  const card = spring({frame: frame - 8, fps, config: {damping: 16, stiffness: 95}});
  const progress = interpolate(frame, [35, 170], [0, 100], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{background: 'linear-gradient(145deg, #110B27 0%, #25134B 53%, #07111F 100%)', overflow: 'hidden'}}>
      <Header index={2} accent={scene.accent} />
      <div style={{position: 'absolute', width: 900, height: 900, left: 90, top: 270, borderRadius: '50%', background: 'radial-gradient(circle, rgba(184,156,255,.20) 0%, rgba(184,156,255,0) 68%)', transform: `scale(${pulse})`}} />
      <div style={{position: 'absolute', top: 290, left: 72, right: 72, transform: `translateY(${(1 - card) * 100}px) scale(${0.94 + card * 0.06})`, opacity: card, border: '1px solid rgba(255,255,255,.20)', borderRadius: 42, padding: '58px 54px 62px', background: 'linear-gradient(160deg, rgba(255,255,255,.14), rgba(255,255,255,.055))', boxShadow: '0 34px 100px rgba(0,0,0,.34)', backdropFilter: 'blur(18px)'}}>
        <div style={{display: 'inline-block', fontFamily: fonts, fontSize: 24, color: '#170E2B', fontWeight: 900, textTransform: 'uppercase', letterSpacing: 4, background: scene.accent, borderRadius: 99, padding: '13px 22px'}}>Recuperação seletiva</div>
        <div style={{fontFamily: fonts, color: '#FFFFFF', fontSize: 88, lineHeight: 1.02, letterSpacing: -4, fontWeight: 850, marginTop: 42}}>{scene.title}</div>
        <div style={{fontFamily: fonts, color: '#C9BDDF', fontSize: 38, lineHeight: 1.35, marginTop: 30}}>{scene.subtitle}</div>
        <div style={{marginTop: 64, height: 24, borderRadius: 20, overflow: 'hidden', background: 'rgba(255,255,255,.11)'}}>
          <div style={{height: '100%', width: `${progress}%`, borderRadius: 20, background: `linear-gradient(90deg, ${scene.accent}, #62E7FF)`, boxShadow: `0 0 30px ${scene.accent}`}} />
        </div>
        <div style={{fontFamily: fonts, display: 'flex', justifyContent: 'space-between', color: '#E9E3F5', fontSize: 25, marginTop: 18}}><span>estado verificado</span><span>{Math.round(progress)}%</span></div>
      </div>
      <Caption text={scene.narration} accent={scene.accent} />
    </AbsoluteFill>
  );
};

const KnownScene: React.FC<{scene: Scene}> = ({scene}) => {
  switch (scene.template) {
    case 'title_card': return <TitleCard scene={scene} />;
    case 'pan_zoom': return <PanZoom scene={scene} />;
    case 'callout': return <Callout scene={scene} />;
  }
};

export const VideoFactoryVideo: React.FC<VideoFactoryProps> = (props) => (
  <AbsoluteFill style={{backgroundColor: props.video.background}}>
    <Audio src={staticFile(props.audioFile)} />
    {props.scenes.map((scene, index) => (
      <Sequence key={scene.template} from={index * 240} durationInFrames={240} premountFor={30}>
        <KnownScene scene={scene} />
      </Sequence>
    ))}
  </AbsoluteFill>
);

