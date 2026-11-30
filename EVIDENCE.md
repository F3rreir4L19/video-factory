# Evidência do MVP1

Data da verificação: 2026-11-30 (America/Sao_Paulo). Resultado global do escopo MVP1: **PASS**, com a limitação auditiva subjetiva declarada abaixo. Nenhum relatório Gemini foi encontrado no workspace.

## A. Preflight

- Ubuntu 24.04.5 LTS, kernel `7.0.0-44-generic`, x86_64.
- CPU: Intel Core i5-1235U, 10 cores/12 threads.
- RAM: 11 GiB; swap 4 GiB.
- GPU: Intel Alder Lake-UP3 GT2 / Iris Xe.
- disco: 468 GiB total, 87 GiB disponíveis no início (81% usado).
- Python 3.12.3; Node 22.22.0; npm 10.9.4.
- FFmpeg/ffprobe 6.1.1-3ubuntu5; Chromium snap disponível.
- eSpeak NG 1.51, binário Ubuntu extraído no projeto sem sudo; voz `pt-br Portuguese_(Brazil)` confirmada.

Licenças e links oficiais estão em `LICENSES.md`. Assinaturas ChatGPT/Gemini não foram tratadas como API e nenhuma credencial foi solicitada.

## B. Renderer

- Remotion headless smoke: **PASS**, MP4 real de 1 s em `experiments/remotion-smoke/smoke.mp4`.
- Motion Canvas: build do projeto mínimo **PASS**; tentativa `motion-canvas render ...` **FAIL** com exit 127 porque a distribuição 3.17.2 não fornece esse CLI. O gate headless, portanto, é **FAIL** para Motion Canvas.
- decisão e licenças: `docs/adr/ADR-0001.md`.

## C/D. Core e vídeo

Comando:

```bash
.venv/bin/video-factory run-mvp1
```

Artefato final:

```text
/home/levi/video-factory/build/video/video-factory-mvp1.mp4
SHA-256 fb4aead523c05d361eefc20c12d8bd3a1553756c974c3c075e3a71fe19b5b4b9
tamanho 4.599.134 bytes
```

`ffprobe`: 1080×1920, 30/1 FPS, 24,000 s, vídeo H.264 `yuv420p` range tv, áudio AAC 48 kHz estéreo, legenda `mov_text` idioma `por`. Os três packets de legenda são 0–8, 8–16 e 16–24 s.

TTS: eSpeak NG local, voz `pt-br`, texto próprio do fixture. WAV SHA `1357eaf13d397396c4196e3f32ce57dea268eac9c81b4384ad8d4d6ed5a5bd54`. Volume no MP4: média -22,1 dB, pico -1,9 dB. Há pausas finais de 2,62/2,23/2,04 s em cada bloco de 8 s, intencionais para não acelerar artificialmente a fala. Alinhamento é por cena, não por palavra.

Tempo medido da etapa Remotion: 101,619 s, concurrency 2. Mux final determinístico: 12,659 s. O renderer usou Chromium headless `/snap/bin/chromium`.

## E. QA e recuperação

QA técnico: **PASS**.

```bash
ffmpeg -v error -xerror -i build/video/video-factory-mvp1.mp4 \
  -map 0:v:0 -map 0:a:0 -f null -
# exit 0, sem erro
```

Frames revisados visualmente: **PASS** (`docs/qa/VISUAL-REVIEW.md`).

| frame | SHA-256 |
|---|---|
| 4 s | `10e44d9b16f02983ccd9e7de2da845f7dfb44cbad6884c43aea0152f9171556d` |
| 12 s | `2296a6fc954e7887111d7b27ab1a328b1ba041a2b52df5e3bc92df1d1bf3db98` |
| 20 s | `c3f8b30c3b5280984f011cd4c5d114532b90340e30e2bed0e03554f5fcd0f084` |

Revisão auditiva: os checks objetivos (provider/voz pt-BR, conteúdo de entrada, duração, volume, silêncios, stream e decode) são **PASS**. Escuta humana independente nesta interface: **NOT_DONE**; reproduzir com `ffplay` para avaliação subjetiva da voz robótica. Isso não é apresentado como voz natural nem como alinhamento por palavra.

### Interrupção e retomada

```bash
.venv/bin/video-factory run-mvp1 --fail-after align
# exit 75, run status INTERRUPTED após validate/tts/align DONE
.venv/bin/video-factory run-mvp1
# cache hits validate/tts/align; retomou render
```

Log da interrupção: `build/logs/20261130T202425.582262Z-18fd57c95c72.jsonl`. Uma primeira retomada revelou 404 no public-dir e uma seguinte revelou `yuvj420p`; ambas ficaram como FAIL nos logs e foram corrigidas, não maquiadas.

### No-op

Invocação `2493bdc574b4`: seis cache hits, zero etapas executadas. Antes/depois: SHA `fb4a...b4b9`, tamanho 4.599.134 e mtime `1796070486` idênticos.

### Regeneração seletiva

O MP4 final foi excluído deliberadamente e a CLI reexecutada. Invocação `8aa9ace0dadf`: cache hits em validate/tts/align/render; somente mux e qa executaram. WAV, SRT e base MP4 mantiveram SHA e mtime. O MP4 regenerado voltou ao mesmo SHA `fb4a...b4b9` e tamanho, provando reprodutibilidade bit a bit sob a mesma toolchain.

## Testes e segurança

```text
pytest: 11 passed
TypeScript: npm run typecheck PASS
pip check: No broken requirements found
npm audit --omit=dev (runtime Remotion): 0 vulnerabilidades
```

Os testes cobrem validação estrita, rejeição de código/template/preset desconhecido, fingerprint, cache físico, hashes, SRT, schema, logs JSONL e contrato do MP4. `build/state.sqlite3` registra run/step/artifact e cada JSONL é parseável.

O experimento Motion Canvas isolado apresentou 1 vulnerabilidade high e 3 moderate na árvore Vite compatível, sem fix compatível automático; não faz parte do runtime vencedor.

## Matriz de aceite

| requisito | resultado | evidência |
|---|---|---|
| `run-mvp1` gera MP4 3 cenas, pt-BR, captions | PASS | MP4/ffprobe/fixture |
| 1080×1920, 30 FPS, 20–40 s | PASS | 1080×1920, 30, 24 s |
| QA audiovisual | PASS técnico + visual; escuta subjetiva NOT_DONE | decode, volume, provider pt-BR, frames |
| segunda execução reaproveita etapas | PASS | invocação `2493bdc574b4` |
| falhas recuperáveis | PASS | failpoint + retomada; delete + regeneração seletiva |
| nenhum gasto adicional obrigatório | PASS | runtimes locais e licenças registradas |
| alinhamento por palavra | NOT_DONE (não era requisito explícito do MVP1) | alinhamento declarado por cena |

## Comandos finais

```bash
cd /home/levi/video-factory
.venv/bin/pytest
npm run typecheck
.venv/bin/video-factory run-mvp1
sha256sum build/video/video-factory-mvp1.mp4
ffplay -autoexit build/video/video-factory-mvp1.mp4
```

