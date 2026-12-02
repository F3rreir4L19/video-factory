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
import {SceneCaption, type WordTiming} from './captions';

type TemplateName =
  | 'title_card' | 'pan_zoom' | 'callout'
  | 'narrative_hook' | 'location_card' | 'kinetic_quote'
  | 'evidence_board' | 'split_focus' | 'resolution_card';
type VisualPreset =
  | 'midnight_cyan' | 'paper_map' | 'signal_violet'
  | 'rainy_night' | 'warm_apartment' | 'phone_glow'
  | 'paper_trail' | 'cold_hallway' | 'dawn_relief';
type MotionPreset = 'slow_push' | 'drift_left' | 'drift_right' | 'pulse_focus' | 'reveal_up' | 'settle';
type AssetId = 'rain_streaks' | 'window_shadow' | 'phone_glow' | 'hallway_lines' | 'receipt_paper' | 'clock_face';
type TransitionType = 'cut' | 'fade' | 'slide' | 'zoom' | 'crossfade';
type EasingPreset = 'linear' | 'ease_in' | 'ease_out' | 'ease_in_out';

type ResolvedTransition = {
  type: TransitionType;
  duration_frames: number;
  duration_seconds: number;
  easing: EasingPreset;
};

type ResolvedScene = {
  scene_index: number;
  start_frame: number;
  start_seconds: number;
  duration_frames: number;
  duration_seconds: number;
  span_frames: number;
  speech_start_frame: number;
  speech_end_frame: number;
  transition: ResolvedTransition;
};

type Scene = {
  template: TemplateName;
  visual_preset: VisualPreset;
  duration_seconds: number | null;
  title: string;
  subtitle: string;
  narration: string;
  accent: string;
  scene_id?: string;
  narrative_role?: string;
  visual_intent?: string;
  motion?: MotionPreset;
  assets?: {asset_id: AssetId; version: '1.0'}[];
};

export type VideoFactoryProps = {
  schema_version: '1.0' | '1.1' | '1.2';
  video: {width: 1080; height: 1920; fps: 30; duration_seconds?: number; duration_frames?: number; background: string; [key: string]: unknown};
  voice:
    | {provider: 'espeak-ng'; language: 'pt-BR'; preset: 'pt-br-default'; speed: number}
    | {provider: 'kokoro-onnx'; language: 'pt-BR'; preset: 'pf_dora' | 'pm_alex' | 'pm_santa'; speed: number};
  captions?: {preset: 'karaoke-card-v1'; max_words_per_group: number; max_characters_per_group: number};
  wordTimings?: WordTiming[];
  scenes: [Scene, Scene, Scene] | Scene[];
  timeline?: {fps: number; total_frames: number; total_seconds: number; scenes: ResolvedScene[]};
  audioFile: string;
};

const fonts = 'Inter, DejaVu Sans, Liberation Sans, sans-serif';

const Header: React.FC<{index: number; total: number; accent: string}> = ({index, total, accent}) => (
  <div style={{position: 'absolute', top: 66, left: 68, right: 68, display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontFamily: fonts, color: '#DCE9F3', fontSize: 23, letterSpacing: 3, textTransform: 'uppercase'}}>
    <span>Video Factory · Local</span>
    <span style={{color: accent, fontWeight: 800}}>{String(index + 1).padStart(2, '0')} / {String(total).padStart(2, '0')}</span>
  </div>
);

type SceneComponentProps = {scene: Scene; index: number; total: number; startFrame: number; durationFrames: number};

const TitleCard: React.FC<SceneComponentProps> = ({scene, index, total}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const entrance = spring({frame, fps, config: {damping: 18, stiffness: 85}});
  const line = interpolate(frame, [10, 90], [0, 1], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{background: 'radial-gradient(circle at 74% 25%, #133854 0%, #07111F 48%, #030812 100%)', overflow: 'hidden'}}>
      <Header index={index} total={total} accent={scene.accent} />
      {[0, 1, 2].map((ring) => (
        <div key={ring} style={{position: 'absolute', width: 650 + ring * 180, height: 650 + ring * 180, right: -240 - ring * 80, top: 170 - ring * 80, border: `2px solid rgba(53,212,255,${0.18 - ring * 0.04})`, borderRadius: '50%', transform: `scale(${0.92 + line * 0.08})`}} />
      ))}
      <div style={{position: 'absolute', left: 72, right: 72, top: 420, transform: `translateY(${(1 - entrance) * 90}px)`, opacity: entrance}}>
        <div style={{fontFamily: fonts, color: scene.accent, fontSize: 27, fontWeight: 800, letterSpacing: 7, textTransform: 'uppercase', marginBottom: 36}}>Prova ponta a ponta</div>
        <h1 style={{fontFamily: fonts, color: '#F8FBFF', fontSize: 108, lineHeight: 0.98, letterSpacing: -5, margin: 0, maxWidth: 880}}>{scene.title}</h1>
        <div style={{height: 8, width: `${line * 390}px`, marginTop: 50, borderRadius: 8, background: scene.accent, boxShadow: `0 0 40px ${scene.accent}`}} />
        <p style={{fontFamily: fonts, color: '#AFC4D6', fontSize: 43, lineHeight: 1.35, marginTop: 42, maxWidth: 820}}>{scene.subtitle}</p>
      </div>
    </AbsoluteFill>
  );
};

const PanZoom: React.FC<SceneComponentProps> = ({scene, index, total, durationFrames}) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, Math.max(1, durationFrames - 1)], [0, 1], {easing: Easing.inOut(Easing.cubic)});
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
      <Header index={index} total={total} accent={scene.accent} />
      <div style={{position: 'absolute', left: 70, top: 220, width: 790, padding: '38px 44px', borderRadius: 30, background: 'rgba(250,247,238,.92)', boxShadow: '0 30px 90px rgba(7,17,31,.22)'}}>
        <div style={{fontFamily: fonts, color: '#183447', fontSize: 76, fontWeight: 850, lineHeight: 1.02, letterSpacing: -3}}>{scene.title}</div>
        <div style={{fontFamily: fonts, color: '#435B68', fontSize: 34, lineHeight: 1.35, marginTop: 22}}>{scene.subtitle}</div>
      </div>
    </AbsoluteFill>
  );
};

const Callout: React.FC<SceneComponentProps> = ({scene, index, total, durationFrames}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const pulse = 0.96 + 0.04 * Math.sin(frame / 13);
  const card = spring({frame: frame - 8, fps, config: {damping: 16, stiffness: 95}});
  const progress = interpolate(frame, [Math.min(35, durationFrames / 5), Math.max(36, durationFrames - 70)], [0, 100], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{background: 'linear-gradient(145deg, #110B27 0%, #25134B 53%, #07111F 100%)', overflow: 'hidden'}}>
      <Header index={index} total={total} accent={scene.accent} />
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
    </AbsoluteFill>
  );
};

const narrativePalettes: Record<string, {background: string; surface: string; ink: string; muted: string}> = {
  rainy_night: {background: '#050A14', surface: '#10233A', ink: '#F5FAFF', muted: '#9AB2C8'},
  warm_apartment: {background: '#21150F', surface: '#5B3829', ink: '#FFF7E8', muted: '#DABFA7'},
  phone_glow: {background: '#080C18', surface: '#17244A', ink: '#F3F7FF', muted: '#9DAFD5'},
  paper_trail: {background: '#171513', surface: '#E8DDCA', ink: '#FFF9ED', muted: '#CDBFA8'},
  cold_hallway: {background: '#071318', surface: '#18343B', ink: '#F0FDFF', muted: '#93B4BA'},
  dawn_relief: {background: '#1A1623', surface: '#BB6E54', ink: '#FFF8EF', muted: '#E0C7BE'},
};

const motionTransform = (motion: MotionPreset | undefined, progress: number) => {
  switch (motion) {
    case 'drift_left': return `translateX(${-36 * progress}px) scale(${1.04 + progress * 0.04})`;
    case 'drift_right': return `translateX(${36 * progress}px) scale(${1.04 + progress * 0.04})`;
    case 'pulse_focus': return `scale(${1.02 + Math.sin(progress * Math.PI * 3) * 0.025})`;
    case 'reveal_up': return `translateY(${48 * (1 - progress)}px) scale(${0.98 + progress * 0.02})`;
    case 'settle': return `scale(${1.06 - progress * 0.06})`;
    case 'slow_push':
    default: return `scale(${1.02 + progress * 0.08})`;
  }
};

const ProceduralAsset: React.FC<{asset: AssetId; accent: string; progress: number; index: number}> = ({asset, accent, progress, index}) => {
  if (asset === 'rain_streaks') {
    return <>{Array.from({length: 18}, (_, line) => <div key={line} style={{position: 'absolute', top: -240 + ((line * 173 + progress * 420) % 2200), left: 40 + ((line * 131) % 980), width: 2, height: 170, transform: 'rotate(14deg)', background: 'linear-gradient(transparent, rgba(167,217,255,.32))'}} />)}</>;
  }
  if (asset === 'window_shadow') {
    return <div style={{position: 'absolute', right: -90, top: 190, width: 760, height: 1050, opacity: .19, transform: 'rotate(-8deg)', backgroundImage: 'linear-gradient(90deg, transparent 46%, #000 47%, #000 53%, transparent 54%), linear-gradient(transparent 47%, #000 48%, #000 53%, transparent 54%)'}} />;
  }
  if (asset === 'phone_glow') {
    return <div style={{position: 'absolute', left: 215, top: 360, width: 650, height: 940, borderRadius: 78, border: `5px solid ${accent}99`, boxShadow: `0 0 ${90 + progress * 70}px ${accent}55, inset 0 0 80px rgba(0,0,0,.8)`, background: 'linear-gradient(165deg,#101B35,#050812)'}} />;
  }
  if (asset === 'hallway_lines') {
    return <svg viewBox="0 0 1080 1920" style={{position: 'absolute', inset: 0, opacity: .32}}><path d="M80 1800 L430 180 L650 180 L1000 1800 M0 1560 L1080 1560 M120 1290 L960 1290" fill="none" stroke={accent} strokeWidth="8" /></svg>;
  }
  if (asset === 'receipt_paper') {
    return <div style={{position: 'absolute', left: 180 + index * 22, top: 420 + index * 18, width: 720, height: 820, transform: `rotate(${-5 + progress * 2}deg)`, background: '#F2E7D3', color: '#2A2520', padding: 55, boxShadow: '0 40px 100px rgba(0,0,0,.48)'}}><div style={{height: 11, background: '#3B332A', marginBottom: 34}} />{Array.from({length: 8}, (_, row) => <div key={row} style={{height: 8, width: `${92 - row * 5}%`, background: row === 5 ? accent : '#958875', marginBottom: 34, opacity: .7}} />)}</div>;
  }
  return <div style={{position: 'absolute', left: 240, top: 360, width: 600, height: 600, border: `14px solid ${accent}88`, borderRadius: '50%', boxShadow: `0 0 80px ${accent}44`}}>{Array.from({length: 12}, (_, tick) => <div key={tick} style={{position: 'absolute', left: 286, top: 16, width: 8, height: 55, background: '#FFF', transformOrigin: '4px 284px', transform: `rotate(${tick * 30}deg)`, opacity: .7}} />)}</div>;
};

const NarrativeScene: React.FC<SceneComponentProps> = ({scene, index, total, durationFrames}) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, Math.max(1, durationFrames - 1)], [0, 1], {extrapolateRight: 'clamp'});
  const palette = narrativePalettes[scene.visual_preset] ?? narrativePalettes.rainy_night;
  const entrance = interpolate(frame, [4, 28], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const assets = scene.assets ?? [];
  const isSplit = scene.template === 'split_focus';
  const isEvidence = scene.template === 'evidence_board';
  const isQuote = scene.template === 'kinetic_quote';
  return (
    <AbsoluteFill style={{background: palette.background, color: palette.ink, overflow: 'hidden'}}>
      <div style={{position: 'absolute', inset: -70, transform: motionTransform(scene.motion, progress), background: `radial-gradient(circle at ${25 + progress * 35}% ${28 + progress * 12}%, ${palette.surface} 0%, ${palette.background} 58%)`}} />
      {assets.map((item, assetIndex) => <ProceduralAsset key={`${item.asset_id}-${assetIndex}`} asset={item.asset_id} accent={scene.accent} progress={progress} index={assetIndex} />)}
      {isSplit && <><div style={{position: 'absolute', left: 74, top: 270, width: 430, height: 950, borderRadius: 38, background: `${palette.surface}CC`, border: `2px solid ${scene.accent}77`}} /><div style={{position: 'absolute', right: 74, top: 430, width: 430, height: 950, borderRadius: 38, background: 'rgba(0,0,0,.36)', border: '2px solid rgba(255,255,255,.16)'}} /></>}
      {isEvidence && <svg viewBox="0 0 1080 1920" style={{position: 'absolute', inset: 0, opacity: .65}}><path d="M180 520 L750 710 L310 1120 L860 1300" fill="none" stroke={scene.accent} strokeWidth="7" strokeDasharray="18 16" /><circle cx="180" cy="520" r="28" fill={scene.accent} /><circle cx="750" cy="710" r="28" fill={scene.accent} /><circle cx="310" cy="1120" r="28" fill={scene.accent} /><circle cx="860" cy="1300" r="28" fill={scene.accent} /></svg>}
      <div style={{position: 'absolute', top: 66, left: 70, right: 70, display: 'flex', justifyContent: 'space-between', fontFamily: fonts, fontSize: 22, letterSpacing: 3, textTransform: 'uppercase', color: palette.muted}}><span>Relato original</span><span style={{color: scene.accent, fontWeight: 800}}>{String(index + 1).padStart(2, '0')} / {String(total).padStart(2, '0')}</span></div>
      <div style={{position: 'absolute', left: 72, right: 72, top: isQuote ? 390 : 245, opacity: entrance, transform: `translateY(${(1 - entrance) * 55}px)`}}>
        <div style={{display: 'inline-flex', padding: '12px 20px', borderRadius: 99, background: scene.accent, color: '#071019', fontFamily: fonts, fontSize: 21, fontWeight: 900, letterSpacing: 3, textTransform: 'uppercase'}}>{scene.narrative_role ?? 'história'}</div>
        {isQuote && <div style={{fontFamily: 'Georgia, serif', fontSize: 180, lineHeight: .7, color: scene.accent, marginTop: 68}}>“</div>}
        <h1 style={{fontFamily: fonts, fontSize: isQuote ? 84 : 91, lineHeight: 1.01, letterSpacing: -4, maxWidth: 900, margin: isQuote ? '-15px 0 0' : '42px 0 0', textShadow: '0 18px 60px rgba(0,0,0,.45)'}}>{scene.title}</h1>
        <p style={{fontFamily: fonts, fontSize: 35, lineHeight: 1.35, maxWidth: 860, color: palette.muted, marginTop: 28}}>{scene.subtitle}</p>
      </div>
      <div style={{position: 'absolute', left: 72, bottom: 420, width: `${Math.max(80, progress * 520)}px`, height: 7, background: scene.accent, borderRadius: 9, boxShadow: `0 0 28px ${scene.accent}88`}} />
    </AbsoluteFill>
  );
};

const KnownScene: React.FC<SceneComponentProps> = (props) => {
  const {scene} = props;
  switch (scene.template) {
    case 'title_card': return <TitleCard {...props} />;
    case 'pan_zoom': return <PanZoom {...props} />;
    case 'callout': return <Callout {...props} />;
    case 'narrative_hook':
    case 'location_card':
    case 'kinetic_quote':
    case 'evidence_board':
    case 'split_focus':
    case 'resolution_card': return <NarrativeScene {...props} />;
  }
};

const easingFor = (preset: EasingPreset) => {
  switch (preset) {
    case 'linear': return Easing.linear;
    case 'ease_in': return Easing.in(Easing.cubic);
    case 'ease_out': return Easing.out(Easing.cubic);
    case 'ease_in_out': return Easing.inOut(Easing.cubic);
  }
};

const TransitionedScene: React.FC<{
  scene: Scene;
  index: number;
  total: number;
  resolved: ResolvedScene;
  incoming?: ResolvedTransition;
  wordTimings?: WordTiming[];
}> = ({scene, index, total, resolved, incoming, wordTimings}) => {
  const frame = useCurrentFrame();
  const outgoing = resolved.transition;
  const incomingProgress = incoming && incoming.duration_frames > 0
    ? interpolate(frame, [0, incoming.duration_frames], [0, 1], {easing: easingFor(incoming.easing), extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})
    : 1;
  const outgoingProgress = outgoing.duration_frames > 0
    ? interpolate(frame, [resolved.duration_frames - outgoing.duration_frames, resolved.duration_frames], [0, 1], {easing: easingFor(outgoing.easing), extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})
    : 0;
  let opacity = 1;
  let translateX = 0;
  let scale = 1;
  if (incoming?.type === 'fade' || incoming?.type === 'crossfade') opacity *= incomingProgress;
  if (incoming?.type === 'slide') translateX += (1 - incomingProgress) * 1080;
  if (incoming?.type === 'zoom') { opacity *= incomingProgress; scale *= 0.92 + incomingProgress * 0.08; }
  if (outgoing.type === 'fade' || outgoing.type === 'crossfade') opacity *= 1 - outgoingProgress;
  if (outgoing.type === 'slide') translateX -= outgoingProgress * 1080;
  if (outgoing.type === 'zoom') { opacity *= 1 - outgoingProgress; scale *= 1 + outgoingProgress * 0.08; }
  return (
    <AbsoluteFill style={{opacity, transform: `translateX(${translateX}px) scale(${scale})`, backgroundColor: '#000'}}>
      <KnownScene scene={scene} index={index} total={total} startFrame={resolved.start_frame} durationFrames={resolved.duration_frames} />
    </AbsoluteFill>
  );
};

const legacyTimeline = (props: VideoFactoryProps): ResolvedScene[] => props.scenes.map((_, index) => ({
  scene_index: index,
  start_frame: index * 240,
  start_seconds: index * 8,
  duration_frames: 240,
  duration_seconds: 8,
  span_frames: 240,
  speech_start_frame: index * 240,
  speech_end_frame: (index + 1) * 240,
  transition: {type: 'cut', duration_frames: 0, duration_seconds: 0, easing: 'linear'},
}));

export const VideoFactoryVideo: React.FC<VideoFactoryProps> = (props) => {
  const resolvedScenes = props.timeline?.scenes ?? legacyTimeline(props);
  return (
    <AbsoluteFill style={{backgroundColor: props.video.background}}>
      <Audio src={staticFile(props.audioFile)} />
      {props.scenes.map((scene, index) => {
        const resolved = resolvedScenes[index];
        const incoming = index > 0 ? resolvedScenes[index - 1].transition : undefined;
        return (
          <Sequence key={`${scene.template}-${index}`} from={resolved.start_frame} durationInFrames={resolved.duration_frames} premountFor={30}>
            <TransitionedScene scene={scene} index={index} total={props.scenes.length} resolved={resolved} incoming={incoming} wordTimings={props.wordTimings} />
          </Sequence>
        );
      })}
      {props.scenes.map((scene, index) => {
        const resolved = resolvedScenes[index];
        const sceneWords = (props.wordTimings ?? []).filter((word) => word.scene_index === index);
        const captionFrom = sceneWords.length > 0
          ? Math.max(0, Math.floor(sceneWords[0].start * props.video.fps) - 5)
          : resolved.start_frame;
        const captionUntil = sceneWords.length > 0
          ? Math.min(
              props.timeline?.total_frames ?? 720,
              Math.ceil(sceneWords[sceneWords.length - 1].end * props.video.fps) + 5,
            )
          : resolved.start_frame + resolved.duration_frames;
        return (
          <Sequence key={`caption-${index}`} from={captionFrom} durationInFrames={Math.max(1, captionUntil - captionFrom)} premountFor={5}>
            <SceneCaption
              text={scene.narration}
              accent={scene.accent}
              sceneIndex={index}
              sceneStartFrame={captionFrom}
              sceneDurationFrames={Math.max(1, captionUntil - captionFrom)}
              wordTimings={props.wordTimings}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};

