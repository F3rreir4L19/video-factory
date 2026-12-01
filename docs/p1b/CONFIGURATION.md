# Contrato de configuração P1-B

O contrato versionado está em `schemas/scene-spec-v1.2.schema.json`. Ele é estrito (`additionalProperties=false`) e não altera os schemas 1.0/1.1.

## Direção narrativa

`video.narration_direction` define o default; `scene.narration_direction` pode substituí-lo integralmente.

- `profile`: `conversational`, `documentary`, `educational`, `suspense` ou `energetic`;
- `desired_speed`: 0,5–2,0 ou `null` para o preset resolver a velocidade;
- `pause_before_seconds` / `pause_after_seconds`: pausas estruturais limitadas;
- `emphases`: ranges não sobrepostos por índice de palavra, com `mild`/`strong`;
- `intensity`: 0–1;
- `intent`: enum fechado.

No adapter Kokoro atual, apenas velocidade é suportada nativamente. Perfil, intensidade, intenção e ênfase permanecem no contrato/relatório como não suportados. Pausas antes/depois são aplicadas pelo compositor da timeline. Isso evita SSML fictício e manipulação artificial de pitch.

## Timing

`video.timing.mode` aceita:

- `automatic`: `lead + áudio efetivo + tail`, limitado por mínimo/máximo;
- `manual`: exige `duration_seconds` por cena e falha se a fala não couber;
- `narrative`: fórmula automática mais pausas estruturais do perfil e da cena.

`leading_safety_seconds` nunca pode ser menor que 100 ms; `trailing_safety_seconds`, 150 ms. A implementação converte tudo para frames antes de montar o áudio. Nenhuma política pode truncar fala.

## Transições

`video.default_transition` é o default e `scene.transition` substitui por cena. Tipos: `cut`, `fade`, `slide`, `zoom`, `crossfade`. Easing: `linear`, `ease_in`, `ease_out`, `ease_in_out`. `cut` exige duração zero; demais aceitam 0,1–2,0 s. A última cena termina em `cut` por definição.

O overlap reduz a timeline global, mas não sobrepõe áudio. O plano persistido registra `start_frame`, `duration_frames`, `span_frames`, limites da fala e transição de cada cena.

## Exemplos e comandos

- informativo/automático: `fixtures/p1b-informative.json`;
- história/narrativo: `fixtures/p1b-story.json`.

```bash
.venv/bin/video-factory export-p1b-schema
.venv/bin/video-factory run-p1b --fixture fixtures/p1b-informative.json
.venv/bin/video-factory run-p1b --fixture fixtures/p1b-story.json
.venv/bin/video-factory run-p1b-demos
```

