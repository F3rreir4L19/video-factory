import React from 'react';
import {Composition} from 'remotion';
import {VideoFactoryVideo, type VideoFactoryProps} from './video';

const defaultProps: VideoFactoryProps = {
  schema_version: '1.0',
  video: {width: 1080, height: 1920, fps: 30, duration_seconds: 24, background: '#07111F'},
  voice: {provider: 'espeak-ng', language: 'pt-BR', preset: 'pt-br-default', speed: 145},
  audioFile: 'generated/narration.wav',
  scenes: [
    {template: 'title_card', visual_preset: 'midnight_cyan', duration_seconds: 8, title: 'Ideias ganham movimento', subtitle: 'Uma demonstração local, simples e reproduzível.', narration: 'Ideias claras ganham força quando texto, som e movimento trabalham juntos.', accent: '#35D4FF'},
    {template: 'pan_zoom', visual_preset: 'paper_map', duration_seconds: 8, title: 'Do roteiro à cena', subtitle: 'Cada etapa deixa uma trilha verificável.', narration: 'Aqui, cada cena nasce de dados validados e segue uma trilha que pode ser verificada.', accent: '#FFCA5C'},
    {template: 'callout', visual_preset: 'signal_violet', duration_seconds: 8, title: 'Pronto para recomeçar', subtitle: 'Falhou? O processo retoma apenas o necessário.', narration: 'Se algo falhar, o processo retoma do ponto certo, sem repetir trabalho válido.', accent: '#B89CFF'},
  ],
};

export const VideoFactoryRoot: React.FC = () => (
  <Composition
    id="VideoFactoryMVP"
    component={VideoFactoryVideo}
    durationInFrames={720}
    fps={30}
    width={1080}
    height={1920}
    defaultProps={defaultProps}
    calculateMetadata={({props}) => ({
      durationInFrames: props.timeline?.total_frames ?? props.video.duration_frames ?? Math.round((props.video.duration_seconds ?? 24) * props.video.fps),
    })}
  />
);

