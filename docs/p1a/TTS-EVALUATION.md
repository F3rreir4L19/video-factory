# Avaliação TTS pt-BR — P1-A

Status de geração: **PASS**. Seleção qualitativa: **NOT_DONE**.

## Comparação local isolada

Texto idêntico com data, números, moeda, siglas, nomes próprios, pausa e pergunta: `fixtures/tts-comparison-pt-BR.txt`. Manifesto completo: `build/p1a/audio-comparison/manifest.json`.

| amostra | duração | wall | RTF | SHA-256 |
|---|---:|---:|---:|---|
| Kokoro `pf_dora` | 25,908 s | 22,560 s | 0,871 | `4494b2b3…d54a3749` |
| Kokoro `pm_alex` | 26,607 s | 22,374 s | 0,841 | `3fd78d8c…dfa5d88` |
| Kokoro `pm_santa` | 27,551 s | 21,015 s | 0,763 | `bdc644da…cd868e6` |
| eSpeak `pt-br-default` | 35,219 s | 0,171 s | 0,00485 | `7a7d41a9…511ae28` |

O processo isolado usou até 1.005.320 KiB de RSS e carregou o modelo em 1,566 s. CPU: Intel i5-1235U. O primeiro run concorrente com Remotion foi descartado como benchmark por contenção.

O vídeo aplica `loudnorm=I=-20:LRA=7:TP=-2` depois de concatenar as três cenas. A faixa final mediu -20,6 dB de média e -2,0 dB de pico, contra -26,9/-6,3 dB antes do ajuste, sem mudar duração ou timestamps.

O fixture P1-A usa `pf_dora` somente como candidata de referência. Funcionamento, RTF ou arquivo gerado não demonstram naturalidade. A escuta deve pontuar sotaque pt-BR, números/moeda, siglas, nomes, pausas/pergunta e artefatos.

## Artefatos e reprodução

```bash
.venv/bin/video-factory compare-tts
ffplay -autoexit build/p1a/audio-comparison/kokoro-pf_dora.wav
ffplay -autoexit build/p1a/audio-comparison/kokoro-pm_alex.wav
ffplay -autoexit build/p1a/audio-comparison/kokoro-pm_santa.wav
ffplay -autoexit build/p1a/audio-comparison/espeak-ng-pt-br-default.wav
```

Kokoro-82M/pesos/vozes declaram Apache-2.0; o wrapper ONNX é MIT. `phonemizer` e eSpeak são GPL-3.0-or-later. O wrapper é comunitário. O upstream declara `lang_code='p'`/eSpeak `pt-br` e alerta que idiomas não ingleses podem ter G2P/dados finos, falas abaixo de 10–20 tokens podem ser fracas e textos muito longos podem acelerar.

Fontes: https://huggingface.co/hexgrad/Kokoro-82M, https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md, https://github.com/thewh1teagle/kokoro-onnx e https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1.
