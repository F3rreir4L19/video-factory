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
SHA-256 204ec3c22bcfbb92973b1de0e1d02cf3f503d43401cba788f91d088ed75a7e2d
tamanho 4.567.125 bytes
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

---

# Evidência P1-A — qualidade audiovisual

Data: 2026-11-30. Esta seção é aditiva; MVP2 não foi iniciado.

## Artefato de referência

```text
/home/levi/video-factory/build/video/video-factory-p1a.mp4
SHA-256 0256ddbac1cb0817749404262cb087ae932bc196ce9e96ad3659615371908ed8
tamanho 4.342.101 bytes
duração 24,000 s
```

`ffprobe`: vídeo H.264 `yuv420p`, 1080×1920, 30/1 FPS; áudio AAC 48 kHz estéreo; legenda `mov_text` idioma `por`. Decodificação integral com `ffmpeg -xerror`: **PASS**. O relatório está em `build/p1a/qa/qa-report.json`.

Captions visíveis são queimadas pelo Remotion e independem do stream do player. O stream SRT/mov_text e o ASS continuam disponíveis. O contact sheet e os frames 4/12/20 mostram o destaque ativo dentro de margens laterais de 70 px e inferior de 104 px; aceite visual humano: **NOT_DONE**.

| amostra visual | SHA-256 |
|---|---|
| frame 4 s | `9216ca50e20851479360c9bcd41fc61d1f4f1bc691d3a161caa4f215ef30cc74` |
| frame 12 s | `324d7ffb18f9746c6e19846de557659c9742159822212c6027795cec5f62c8d3` |
| frame 20 s | `9c48ccabc1355accd2cdd14671151c7fbb57aca25dd3581e3c16ad968ced32ed` |

## TTS

Kokoro ONNX 0.6.1, modelo FP32 e vozes validados antes do uso:

- modelo SHA `beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a`;
- vozes SHA `bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d`;
- execução CPU, local, sem API ou custo incremental;
- normalização EBU R128 `I=-20:LRA=7:TP=-2`; MP4 medido em média -20,6 dB e pico -2,0 dB;
- eSpeak NG preservado por `run-mvp1` e como quarta amostra comparativa.

Benchmark isolado do texto comparativo: Kokoro RTF 0,763–0,871, load 1,566 s, pico 1.005.320 KiB; eSpeak RTF 0,00485. Detalhes e hashes: `docs/p1a/TTS-EVALUATION.md` e `build/p1a/audio-comparison/manifest.json`.

As quatro amostras foram geradas com números, moeda, siglas, pausas e nomes. Naturalidade/pronúncia/seleção: **NOT_DONE**, pois não houve escuta humana. `pf_dora` é só a candidata usada no vídeo de referência.

## Timestamps e captions

`build/p1a/captions/words.pt-BR.json` registra:

- 42 palavras e cobertura lexical 1,0;
- zero tokens não correspondidos;
- tempos finitos, monotônicos, não sobrepostos e dentro do vídeo;
- 10 grupos; máximo observado 5 palavras e 29 caracteres;
- `independent_forced_alignment=false`;
- `quality_status=NOT_DONE`.

O método projeta durações de fonemas do próprio Kokoro, portanto a integridade estrutural é **PASS**, mas precisão absoluta contra limites humanos é **NOT_DONE**. MFA 3.4.5 é candidato principal para validação e WhisperX 3.8.6 é comparador. Motivos, pesos, licenças e gate proposto: `docs/p1a/ALIGNMENT-EVALUATION.md`.

## Recuperação e cache

- primeira execução: invocação `bda95862813e`, sete etapas executadas, QA técnico PASS;
- no-op pré-normalização: `9f9afb563123`, sete cache hits, zero etapas executadas, 1,05 s;
- corrupção controlada apenas do ASS: `6d84127954db`, cache hits `validate`/`tts`; regenerou `align` e dependentes; MP4 retornou ao SHA anterior;
- `--fail-after align`: exit 75 depois de gravar alinhamento válido;
- retomada `8ee9d8c8df72`: sete cache hits, zero etapas executadas, mesmo SHA anterior.

Depois da medição objetiva de -26,9 dB médio/-6,3 dB pico, o provider recebeu normalização local. A invocação final `29223bc85e61` preservou `validate`, regenerou TTS e dependentes, e terminou com QA PASS e o SHA atual acima.
O no-op final normalizado `7b7f5cfb82cf` teve sete cache hits, zero etapas executadas e concluiu em 1,19 s com o SHA atual.

O MVP1 preservado foi reexecutado após P1-C: invocação `1fd9a5e2d217`, seis etapas e QA PASS, SHA atual `204ec3c22bcfbb92973b1de0e1d02cf3f503d43401cba788f91d088ed75a7e2d`.

## Testes e dependências

```text
pytest: 17 passed
TypeScript: npm run typecheck PASS
pip check: No broken requirements found
npm audit --omit=dev: 0 vulnerabilities
```

## Matriz P1-A

| requisito | resultado | observação |
|---|---|---|
| Kokoro pt-BR local/CPU + amostras iguais | PASS técnico | quatro WAVs e manifesto |
| escolha/naturalidade vocal | NOT_DONE | exige escuta humana |
| eSpeak fallback e MVP1 preservados | PASS | compatibilidade real executada |
| timestamps por palavra estruturais | PASS | 42/42, monotônicos, sem overlap |
| precisão temporal suficiente | NOT_DONE | sem gold humano pt-BR |
| captions queimadas + SRT/ASS | PASS técnico | frames, JSON, SRT, ASS, mov_text |
| aceite visual humano | NOT_DONE | checklist entregue |
| 1080×1920/30/H.264/AAC/decode | PASS | ffprobe + decode integral |
| cache/no-op/seletiva/retomada | PASS | invocações acima |
| zero custo incremental/API paga | PASS | runtimes/modelos locais |
| MVP2 não iniciado | PASS | sem serviços/publicação/dashboard |

---

# Evidência P1-B — direção narrativa, timing e transições

Data: 2026-12-01. Escopo aditivo; MVP2 não iniciado.

## Artefatos demonstrativos

| vídeo | modo | duração planejada / real | SHA-256 | QA técnico |
|---|---|---:|---|---|
| informativo | `automatic` | 23,000000 / 23,019 s | `959e0417b656f49593f84ec52e0311df0fe6e65b757ae18c5f2a3efb8d0720e9` | PASS |
| história | `narrative` | 22,966667 / 22,976 s | `8b3786146bd6245ba85b53e01bf4bd9ec934d0dd9465a710fd85368abb440bfe` | PASS |

Ambos têm 1080×1920, 30 FPS, H.264 `yuv420p`, AAC, `mov_text por`, duração compatível com a timeline e decodificação integral. Os relatórios estão em `build/p1b/p1b-informative/qa/` e `build/p1b/p1b-story/qa/`.

O informativo resolveu 690 frames, com fade 0,5 s, slide 0,6 s e cut final. A história resolveu 689 frames, com crossfade 0,8 s, zoom 0,7 s e cut final. Os overlaps fecham exatamente nos `start_frame`; fala e captions permanecem na timeline global sem overlap de áudio.

Frames centrais e no meio de cada overlap foram inspecionados. A primeira versão mantinha duas captions durante a transição; o defeito foi corrigido para exibir texto temporizado somente entre a primeira e a última palavra da cena. Essa inspeção do agente não substitui aceite visual humano, que continua **NOT_DONE**.

## Integridade de áudio e captions

O diagnóstico completo está em `docs/p1b/AUDIO-DIAGNOSTIC.md`. No P1-A, WAV bruto/processado e MP4 mantiveram onset aproximado de 37 ms sem lag observável. P1-B adiciona margens explícitas e preserva bruto por cena.

Nos seis segmentos P1-B:

- `all_scene_boundaries_preserved=true`;
- onset composto corresponde ao bruto + margem em até 80 ms;
- onset do MP4 corresponde ao WAV composto;
- final da fala permanece em ambos;
- guard inicial existe e a fala termina dentro do span;
- captions ficam dentro da fala da própria cena e da timeline.

Isso é **PASS de integridade temporal**. Naturalidade/articulação do primeiro fonema é **NOT_DONE**.

## Direção e amostras

Cinco WAVs comparáveis foram gerados em `build/p1b/narration-samples/`: `conversational` 1,00×, `documentary` 0,94×, `educational` 0,92×, `suspense` 0,88× e `energetic` 1,08×. O manifesto registra hashes, durações, capabilities e controles não suportados.

Kokoro aplica somente velocidade. Perfil semântico, intenção, intensidade e ênfase são representáveis, mas declarados não suportados; pausas antes/depois são estruturais. Preferência/naturalidade dos presets: **NOT_DONE** até escuta cega.

## Cache, seletiva e recuperação

- no-op final dos dois demos (`c40477759e43`, `75cadb5e4034`): nove cache hits por vídeo, zero etapas executadas, mesmos hashes;
- corrupção física de `frame-004167ms.png` para 17 bytes (`fe01151e709d`): oito cache hits e somente `qa` executado; o frame foi restaurado e o MP4 manteve SHA;
- interrupção deliberada depois de `timing`: exit 75 e status `INTERRUPTED`;
- retomada `c3008e49983b`: cache hits `validate`/`tts`/`timing`, execução de `audio` a `qa`, QA PASS.

O teste de corrupção comprova que SQLite `DONE` não basta: tamanho/SHA físicos participam do hit.

## Testes e segurança

```text
pytest: 30 passed
TypeScript: npm run typecheck PASS
git diff --check: PASS
```

Há testes para schemas legados, schema 1.2, campos extras/código/URL/provider remoto, enums desconhecidos, ranges de ênfase, capabilities, três modos temporais, overlaps, recusa de truncamento, compositor com impulsos no começo/fim e proibição de `silenceremove`/`acrossfade`.

## Matriz P1-B

| requisito | resultado | evidência |
|---|---|---|
| diagnosticar corte inicial | PASS técnico | comparação por estágio; sem perda/offset encontrado |
| naturalidade do primeiro fonema | NOT_DONE | exige escuta humana |
| `NarrationDirection` independente | PASS | schema 1.2 + `narration.py` |
| capabilities reais por provider | PASS | direction report; só velocidade aplicada |
| cinco presets e amostras | PASS técnico | 5 WAVs + manifesto; preferência NOT_DONE |
| timing automatic/manual/narrative | PASS | resolver + testes + dois demos |
| sem freeze/corte/desync | PASS técnico | timeline, limites, captions e decode |
| cut/fade/slide/zoom/crossfade | PASS técnico | renderer allowlisted + fixtures + timeline |
| personalização vídeo/cena | PASS | defaults e overrides nos dois fixtures |
| dois vídeos demonstrativos | PASS técnico | MP4s e QA acima |
| idempotência/seletiva/recuperação | PASS | logs e invocações acima |
| aprovação vocal/visual humana | NOT_DONE | `docs/qa/P1B-REVIEW.md` |
| zero custo/API paga/MVP2 | PASS | apenas toolchain local existente |

---

# Evidência P1-C — experimentos audiovisuais controlados

Data: 2026-12-01. Defaults P1-B preservados; MVP2 não iniciado.

## Diretório de comparação

`build/p1c-comparison/` contém:

- três WAVs de voz: `pf_dora`, `pm_alex`, `pm_santa`;
- cinco WAVs de perfil com `pf_dora` constante;
- vídeos `baseline.mp4`, `visual-first.mp4`, `audio-first.mp4`;
- timelines, props, QA, frames, manifesto, relatório e instruções.

O manifesto registra que o experimento de voz não muda perfil, o experimento de perfil não muda voz e o experimento de timing não muda voz nem roteiro.

## Vozes e perfis

As três vozes receberam texto idêntico, speed 1,0 e nenhum perfil alternativo:

| voz | SHA-256 |
|---|---|
| `pf_dora` | `70271ef3c98bc97757821e68603c60243cf1aab0a08fe3c8240d05a740805dce` |
| `pm_alex` | `f67e36a1d955feb984600906c2f8eecc083ce1cd56c763ef01a7f8e8f3dab9f8` |
| `pm_santa` | `dbb0ed742914acc74b687c588834e4cb9ed19d6c9ebb1d45be836cb8a57e5acd` |

Os perfis usam `pf_dora`; `conversational` é bit a bit igual à amostra de voz `pf_dora`, comprovando que não houve variável escondida. Documentary/educational/suspense/energetic mudam apenas a velocidade allowlisted. Preferência e melhora de entonação: **NOT_DONE**.

## Timing audiovisual

| variante | offsets reais | duração planejada / real | SHA-256 | QA |
|---|---|---:|---|---|
| baseline | +500/+667/+400 ms | 22,966667 / 22,976 s | `8b3786146bd6245ba85b53e01bf4bd9ec934d0dd9465a710fd85368abb440bfe` | PASS |
| visual-first | +200 ms | 23,166667 / 23,168 s | `b65fc87f536b79e485c0733c50b6ebd884b6c120872c8502c86f8096d2704276` | PASS |
| audio-first | −133,333 ms | 23,500000 / 23,509 s | `56b5f0504afb1baab3e15cb5bc559f0e1466d6e873e2ec6b6bbe7af960b713f7` | PASS |

O audio-first solicitado em −150 ms foi quantizado ao frame mais próximo em 30 FPS. O relógio da fala, WAV e timestamps são os mesmos nas três variantes. QA confirma:

- streams H.264/AAC/mov_text e decode integral;
- duração compatível com a timeline;
- limites bruto → composto → MP4 preservados;
- falas adjacentes não sobrepostas;
- captions dentro da timeline e relógio inalterado.

Inspeção visual em 8,62 s no audio-first mostrou `Vento` destacado sobre a cena anterior antes do cue visual, confirmando que captions permanecem sincronizadas quando o áudio antecede a imagem. Avaliação humana posterior classificou audio-first em primeiro, baseline em segundo e visual-first em terceiro; voz, perfil e captions completos continuam **NOT_DONE**.

## Alteração mínima necessária

Voz, perfil e margem visual-first já eram configuração. Audio-first exigiu separar `SceneCaption` da `Sequence` visual e adicionar `retime_visual_cues()` experimental. A mudança não altera defaults: baseline P1-B continua com sua timeline original.

## Status

| item | resultado |
|---|---|
| três vozes isoladas | PASS técnico |
| cinco perfis isolados | PASS técnico |
| três vídeos com mesmas variáveis exceto timing | PASS técnico |
| integridade de áudio/captions/duração | PASS |
| escolha de voz | NOT_DONE |
| escolha de perfil | NOT_DONE |
| escolha de timing | audio-first preferido; baseline segundo; visual-first terceiro |
| regressão MVP1/P1-A/P1-B | PASS |

## Cache e regressão final P1-C

- no-op `0e48d3d31b5b`: sete cache hits, zero etapas executadas, hashes preservados;
- MVP1 `1fd9a5e2d217`: PASS;
- P1-A `c16a4d84ca72`: PASS técnico, qualidade humana NOT_DONE;
- P1-B informativo `7ba0018acc9d`: PASS;
- P1-B story `5f830039466b`: nove cache hits, PASS.

Portanto, a regressão MVP1/P1-A/P1-B é **PASS**.

---

# Evidência MVP2-A — primeira produção criativa assistida

Data: 2026-12-01. Resultado técnico: **PASS**. Qualidade humana do vídeo completo: **NOT_DONE**.

## Contrato e fronteiras

- `CreativePlan` 2.0 estrito e schema `schemas/creative-plan-v2.schema.json`;
- 14 cenas, 360 palavras, roteiro integral e proveniência;
- prompt reutilizável em `docs/mvp2a/CREATIVE-PLAN-PROMPT.md`;
- fluxo separado `prepare-mvp2a` → `approve-mvp2a` → `run-mvp2a`;
- recibo `approvals/mvp2a-first-story.approval.json` ligado ao SHA `b647170969625f755a24c0a9a433702732fc94fe5019f87312e471002836642a`;
- catálogo com seis assets procedurais próprios, MIT, sem URL ou path no plano;
- testes rejeitam código, shell, componente, URL, path, provider, template, movimento, asset e timing desconhecidos.

## Vídeo real

```text
/home/levi/video-factory/build/video/video-factory-mvp2a-mvp2a-first-story.mp4
SHA-256 cc856d83a1ecd6004cc00c6c34d8bae216e24e38fcfea41bd250df8e173cd8a6
tamanho 28.771.870 bytes
duração 165,952 s
```

`ffprobe` e QA: H.264 `yuv420p`, 1080×1920, 30 FPS, AAC 48 kHz estéreo, `mov_text por`, um stream de vídeo, áudio presente, legenda presente e duração compatível. Decode integral com `ffmpeg -xerror`: **PASS**.

Timeline: 4.978 frames/165,933333 s; 14 offsets audio-first de −0,133333 s; fala não truncada, margens preservadas, transições consistentes e sem sobreposição adjacente. Captions permanecem dentro da fala e da timeline. Diagnóstico bruto → WAV composto → MP4: 14/14 limites preservados.

Oito frames representativos foram inspecionados tecnicamente. Mostram seis famílias de templates, presets distintos, captions queimadas com destaque e conteúdo dentro do quadro. Aceite de estética, ritmo e contraste: **NOT_DONE**, conforme `docs/qa/MVP2A-REVIEW.md`.

## Tempos e recursos

| etapa | tempo |
|---|---:|
| TTS determinístico | 147,641 s |
| render | 688,718 s |
| mux | 100,118 s |
| QA | 24,310 s |

Decode adicional: 8,12 s, pico 180.844 KiB, zero swap. Pico de recurso do render completo não foi medido: **NOT_DONE**.

## Recuperação e cache

- failpoint após timing: exit 75 e status `INTERRUPTED`;
- retomada `bf9b77d7b35d`: cache hits `validate/tts/timing`, executou as seis etapas restantes;
- sessão ONNX padrão foi identificada como não determinística; adapter v4 fixa seed 0, execução CPU sequencial/determinística e um thread, separa métricas voláteis e remove paths absolutos dos artefatos funcionais;
- duas sessões curtas independentes retornaram áudio SHA `6cb9eb405008473f439eb132d871c34f645b4b6c698f49fcbb5ee55330abe3b9`, mesmos 85.184 samples e mesmos timings;
- uma segunda síntese das 14 cenas em `/tmp` retornou 14/14 WAVs, `timings.json` e direction report bit a bit iguais aos do workspace;
- reconstruções v3 `6ad45bbdc46f` e v4 `983abdce5fb1` retornaram ao mesmo MP4 SHA final;
- no-op final `24f35f534eb5`: nove cache hits, zero etapas executadas e o mesmo MP4 SHA final;
- corrupção física: `frame-006833ms.png` reduzido de 473.034 para 17 bytes;
- recuperação `8230947a7e13`: oito cache hits, somente QA executado; frame restaurado ao SHA `e48d3cbdc6e4fc818fb1cd38d3ddbe7578da251a8a9f3f3f9a7b0a2cf06767ec`; MP4 manteve SHA, tamanho e mtime.

## Matriz de aceite MVP2-A

| requisito | resultado |
|---|---|
| briefing → planejamento assistido | PASS: briefing, prompt e fixture original |
| validação do planejamento | PASS: contrato/schema/testes |
| aprovação separada e vinculada | PASS técnico; qualidade humana NOT_DONE |
| planejamento → vídeo real | PASS |
| narrativa contínua e cenas variadas | PASS estrutural; avaliação humana NOT_DONE |
| componentes existentes reutilizados | PASS |
| reprodução/cache/recuperação | PASS |
| QA técnico integral | PASS |
| serviço pago adicional obrigatório | PASS: nenhum |
| autonomia total | NOT_DONE e não declarada |

Relatório detalhado: `docs/mvp2a/TECHNICAL-REPORT.md`.

## Gates finais — 2026-12-02

- `.venv/bin/pytest`: 56 testes, **PASS**;
- `npm run typecheck`: **PASS**;
- regressão `.venv/bin/video-factory run-mvp1`, invocação `96c8bfab5f4c`: **PASS**, SHA `204ec3c22bcfbb92973b1de0e1d02cf3f503d43401cba788f91d088ed75a7e2d`;
- decode integral com `ffmpeg -xerror` do MVP1 e do MVP2-A: **PASS**;
- no-op MVP2-A `24f35f534eb5`: nove cache hits, nenhuma etapa executada e SHA final preservado;
- `git diff --check`: **PASS** antes dos commits locais.


## MVP2-B — evidências (2026-12-02, branch `feat/mvp2b-llm-planner`)

Relatório completo: `docs/mvp2b/REPORT.md`. Resumo verificável:

- `.venv/bin/pytest -rs`: 163 passed, 2 skipped (`test_generated_artifacts.py:75` e `:100`, artefatos de `build/` ausentes); 109 testes novos;
- `npm run typecheck`: PASS; `npm audit`: 6 HIGH de causa única (`ws@8.21.0`), sem mudança de dependências (`docs/mvp2b/DECISIONS.md` §8);
- `run-mvp1`: PASS; `run-mvp2a` do fixture já aprovado: PASS com as 9 etapas executadas, 165,952 s; `ffmpeg -xerror` PASS nos dois MP4;
- os SHA-256 dos MP4 gerados nesta VM (MVP1 `7e1fb711…`, MVP2-A `2203098c…`) diferem dos registrados acima porque o contêiner não é bit a bit reproduzível entre toolchains; durações idênticas;
- plano demo `a-maquina-sete`: validado (`048e9312…`), **sem recibo e sem render**; fala bruta medida em 132,95 s (projeção final ≈ 154 s, não verificada);
- integração com LLM real: **NOT_DONE**; adaptador testado só contra stub em loopback; custo incremental US$ 0.

## MVP2-B-R1 (2026-12-02)

Veredito: **NÃO PASS — chamada real bem-sucedida NOT_DONE** (sem `OPENROUTER_API_KEY`). Detalhes por critério em `docs/mvp2b/r1/REPORT.md`; evidência em `docs/mvp2b/r1/evidence/`.

- pytest `-rs`: 235 passed, 0 skipped; typecheck PASS; `npm audit`: 0 vulnerabilidades (`overrides` `ws` 8.23.1 após regressão: smoke Remotion isolado, `run-mvp1` + `run-mvp2a` completos, ffmpeg `-xerror` PASS nos dois MP4; SHAs `204ec3c2…` e `cc856d83…` iguais aos históricos).
- OpenRouter: preço zero de `google/gemma-4-31b-it:free` provado no catálogo público; 401 real com chave falsa tratado e sem vazamento; 429/timeout/truncamento/resposta inválida **somente com mock**.
- Revisão independente: 1 HIGH (bypass de host `openrouter.ai.`/IDNA) + 8 LOW corrigidos com testes.

## MVP2-B-R2 (2026-12-03)

Veredito: **PASS técnico offline; geração real NOT_DONE** (nenhuma completion feita). Relatório: `docs/mvp2b/r2/REPORT.md`; evidência: `docs/mvp2b/r2/evidence/`, `docs/mvp2b/r2/preflight/`; entrada real preservada: `docs/mvp2b/r1/real-run-nemotron/`.

- pytest `-rs`: 326 passed, 2 skipped; typecheck PASS; `npm audit` 0.
- `run-mvp1` PASS + `ffmpeg -xerror` PASS; MP4 `7e1fb711…`, idêntico ao produzido pelo commit base nesta VM.
- `run-mvp2a --fail-after props` com o recibo existente: etapas até props executadas; render do MVP2-A NOT_DONE.
- Revisões independentes de QA e segurança; achados corrigidos em `c3e6892`, `39bca22` e no commit final (DECISIONS §18).
- Geração real **bloqueada**: sem `OPENROUTER_API_KEY` na VM; confiabilidade contra modelo real não demonstrada.
