# Relatório técnico — MVP2-A

Data: 2026-12-01. Projeto: `o-andar-que-nao-existia`.

## Resultado

- status técnico: **PASS**;
- qualidade humana de voz, narrativa e visual: **NOT_DONE**;
- vídeo: `build/video/video-factory-mvp2a-mvp2a-first-story.mp4`;
- SHA-256: `cc856d83a1ecd6004cc00c6c34d8bae216e24e38fcfea41bd250df8e173cd8a6`;
- 1080×1920, 30 FPS, H.264 `yuv420p`, AAC 48 kHz estéreo, `mov_text por`;
- duração planejada: 165,933333 s; duração MP4: 165,952 s;
- roteiro: 360 palavras, 14 cenas e 100% de cobertura lexical estrutural;
- timing: audio-first, −4 frames/−133,333 ms em todas as cenas.

## Tempos medidos

| etapa | tempo |
|---|---:|
| validate | 0,001 s |
| TTS Kokoro determinístico, 14 cenas | 147,641 s |
| timing | 0,005 s |
| composição de áudio | 3,073 s |
| alinhamento | 0,012 s |
| props | 0,004 s |
| Remotion | 688,718 s |
| mux FFmpeg | 100,118 s |
| QA | 24,310 s |

O decode integral adicional medido com `/usr/bin/time -v` levou 8,12 s, pico RSS 180.844 KiB e zero swap. O pico do render completo não foi medido externamente; consumo máximo total permanece **NOT_DONE**.

## Recuperação, cache e integridade

- failpoint depois de `timing`: exit 75, run `INTERRUPTED` com três etapas fisicamente válidas;
- retomada: cache hits `validate/tts/timing`, execução de `audio` a `qa`;
- no-op: nove cache hits, zero etapas executadas, mesmo SHA;
- corrupção controlada: `frame-006833ms.png` foi reduzido de 473.034 para 17 bytes;
- recuperação: somente `qa` executou; frame voltou ao SHA `e48d3cbd…f06767ec` e o MP4 manteve SHA, tamanho e mtime.

Isso comprova que SQLite `DONE` isolado não basta: existência, tamanho e SHA-256 físicos são necessários.

## Limitações e riscos

- Kokoro aplica velocidade; perfil, intenção, intensidade e ênfase permanecem declarativos/não suportados.
- Timestamps vêm da projeção de durações do próprio Kokoro, não de forced alignment independente.
- A inspeção de oito frames mostrou captions dentro das margens e variação visual; não substitui assistir ao vídeo completo.
- Fundos procedurais de `evidence_board` podem competir com subtítulos de cena; contraste e ritmo precisam de revisão humana.
- Não há música, efeitos sonoros, fotos ou vídeo externo nesta entrega.
- Remotion reencoda no render e FFmpeg reencoda no mux; 788,836 s foram gastos nessas duas etapas. Otimização futura deve preservar determinismo e QA.
- A voz `pf_dora` e a história são referências provisórias, não escolhas qualitativas definitivas.
- Uma reconstrução com a sessão ONNX paralela padrão revelou áudio não determinístico. O adapter v4 foi corrigido com seed 0, CPU sequencial/determinística, métricas fora dos artefatos funcionais e referências independentes do path. Uma nova sessão em outro diretório produziu 14/14 WAVs, timing e direction report bit a bit iguais. Reconstruções v3 e v4 retornaram ao mesmo MP4 SHA final.

## Reprodução

```bash
.venv/bin/video-factory prepare-mvp2a --plan fixtures/mvp2a-first-story.json
.venv/bin/video-factory approve-mvp2a --plan fixtures/mvp2a-first-story.json --approved-by "Nome do revisor" --output approvals/mvp2a-first-story.approval.json
.venv/bin/video-factory run-mvp2a --plan fixtures/mvp2a-first-story.json --approval approvals/mvp2a-first-story.approval.json
ffmpeg -v error -xerror -i build/video/video-factory-mvp2a-mvp2a-first-story.mp4 -map 0:v:0 -map 0:a:0 -f null -
```
