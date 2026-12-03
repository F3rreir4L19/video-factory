# Video Factory — MVP1 a MVP2-A local

Status verificado em 2026-12-02: **PASS técnico** para MVP1, P1-A, P1-B, P1-C e MVP2-A. Audio-first foi a preferência humana informada para histórias e é usado no MVP2-A em −4 frames; defaults históricos foram preservados. Qualidade humana do novo vídeo e precisão temporal independente continuam **NOT_DONE**. Tudo permanece local, sem dashboard, VPS, n8n, agendador, publicação ou API paga.

## Resultados atuais

- MVP2-A: `build/video/video-factory-mvp2a-mvp2a-first-story.mp4`, 165,952 s, SHA-256 `cc856d83a1ecd6004cc00c6c34d8bae216e24e38fcfea41bd250df8e173cd8a6`
- P1-B informativo: `build/video/video-factory-p1b-p1b-informative.mp4`
- P1-B história: `build/video/video-factory-p1b-p1b-story.mp4`
- P1-B: direção narrativa tipada, timing `automatic`/`manual`/`narrative`, margens de áudio e transições `cut`/`fade`/`slide`/`zoom`/`crossfade`
- P1-A: `build/video/video-factory-p1a.mp4`, SHA-256 `0256ddbac1cb0817749404262cb087ae932bc196ce9e96ad3659615371908ed8`
- MVP1/eSpeak preservado: `build/video/video-factory-mvp1.mp4`
- ambos: 1080×1920, 30 FPS, 24,000 s, H.264 `yuv420p`, AAC 48 kHz e `mov_text` `por`
- P1-A: Kokoro ONNX local, 42 palavras, 100% de cobertura lexical estrutural e captions queimadas com destaque por palavra
- roteiro P1-A: `fixtures/p1a.json`; evidência detalhada: `EVIDENCE.md`

Reproduzir:

```bash
ffplay -autoexit build/video/video-factory-mvp2a-mvp2a-first-story.mp4
ffplay -autoexit build/video/video-factory-p1b-p1b-informative.mp4
ffplay -autoexit build/video/video-factory-p1b-p1b-story.mp4
ffplay -autoexit build/video/video-factory-p1a.mp4
# ou
mpv build/video/video-factory-mvp1.mp4
```

## Bootstrap sem sudo

Requisitos do host: Ubuntu, Python 3.12+, Node 22+, npm, FFmpeg/ffprobe, Chromium, `apt` e `dpkg-deb`. O script cria `.venv`, instala os pacotes travados e, se necessário, extrai o binário Ubuntu do eSpeak NG em `.local-tools/` sem alterar o sistema.

```bash
./scripts/bootstrap-local.sh
```

Nenhuma chave, assinatura ou API é necessária. O download inicial dos pacotes usa somente os repositórios Ubuntu, PyPI e npm; o render posterior é local.

## Preparar e executar o P1-A

Depois do bootstrap do MVP1, instale o extra local e baixe os dois artefatos oficiais verificados por SHA-256. O download não ocorre silenciosamente durante um render.

```bash
.venv/bin/pip install -e '.[p1a]'
./scripts/setup-kokoro.sh
.venv/bin/video-factory compare-tts
.venv/bin/video-factory run-p1a
```

As amostras equivalentes ficam em `build/p1a/audio-comparison/`. Escute as quatro antes de aprovar uma voz; `pf_dora` no vídeo é uma candidata de referência, não uma seleção qualitativa aprovada.

## Executar o P1-B

O P1-B reutiliza o Kokoro local do P1-A e adiciona somente contratos e processamento local:

```bash
.venv/bin/video-factory run-p1b-demos
.venv/bin/video-factory generate-p1b-narration-samples
```

Os dois fixtures são `fixtures/p1b-informative.json` e `fixtures/p1b-story.json`. O schema 1.2 permanece estrito: direção, timing, easing e transições são enums/presets allowlisted. Perfil, intenção, intensidade e ênfase podem ser representados, mas o relatório de capacidades registra que o Kokoro atual aplica somente velocidade; pausas antes/depois são aplicadas pelo compositor temporal. Nada é convertido em SSML, código ou parâmetro não suportado.

Cada execução persiste `timeline-plan.json`, áudio bruto por cena, relatório de direção, timestamps, QA de mídia e comparação de limites do áudio bruto → WAV composto → MP4. Os perfis comparáveis ficam em `build/p1b/narration-samples/`; preferência de voz/perfil continua `NOT_DONE` até escuta humana.

## Executar os experimentos P1-C

```bash
.venv/bin/video-factory run-p1c-experiments
```

O diretório `build/p1c-comparison/` recebe três vozes Kokoro com o mesmo texto/velocidade, cinco perfis com a mesma voz e três vídeos com o mesmo WAV, roteiro e composição: baseline atual, visual-first +200 ms e audio-first configurado em −150 ms (quantizado a −133 ms em 30 FPS). O comando não altera defaults do P1-B.

Manifesto, relatório e instruções ficam no próprio diretório. A avaliação a registrar está em `docs/qa/P1C-REVIEW.md`.

## Executar o MVP1 preservado

```bash
.venv/bin/video-factory run-mvp1
```

A saída JSON informa etapas executadas, cache hits, SHA e caminhos absolutos. Execuções idênticas não modificam o MP4. Estado recuperável fica em `build/state.sqlite3`; cada invocação escreve um JSONL separado em `build/logs/`.

Comandos úteis:

```bash
.venv/bin/video-factory show-state
.venv/bin/video-factory export-schema
.venv/bin/video-factory export-p1a-schema
.venv/bin/video-factory export-p1b-schema
.venv/bin/video-factory export-p1c-schema
.venv/bin/pytest
npm run typecheck
```

Simular interrupção recuperável:

```bash
.venv/bin/video-factory run-mvp1 --fail-after align  # retorna 75 deliberadamente
.venv/bin/video-factory run-mvp1                     # retoma as etapas válidas
```

## Produção assistida MVP2-A

O fluxo não chama uma API de LLM. Use `docs/mvp2a/CREATIVE-PLAN-PROMPT.md` e `schemas/creative-plan-v2.schema.json` com ChatGPT, Gemini, Antigravity ou edição manual; depois valide e aprove explicitamente:

```bash
.venv/bin/video-factory prepare-mvp2a --plan fixtures/mvp2a-first-story.json
.venv/bin/video-factory approve-mvp2a --plan fixtures/mvp2a-first-story.json \
  --approved-by "Nome do revisor" --output approvals/mvp2a-first-story.approval.json
.venv/bin/video-factory run-mvp2a --plan fixtures/mvp2a-first-story.json \
  --approval approvals/mvp2a-first-story.approval.json
```

Qualquer mudança no JSON invalida o recibo pelo SHA-256. A aprovação cobre render do candidato técnico; o checklist subjetivo está em `docs/qa/MVP2A-REVIEW.md`.

## Planejamento MVP2-B (briefing → plano validado)

O MVP2-B gera um CreativePlan 2.0 validado e revisável a partir de um briefing, **parando antes da aprovação**. LLM é opcional; o fluxo offline funciona sem nenhum.

```bash
.venv/bin/video-factory export-capabilities
.venv/bin/video-factory plan-mvp2b --briefing docs/mvp2b/demo/briefing.md \
  --provider manual-import --candidate docs/mvp2b/demo/candidate.json
.venv/bin/video-factory validate-mvp2b --plan docs/mvp2b/demo/plan.validated.json   # somente leitura
```

A saída fica em `build/mvp2b/<run_id>/` (briefing, prompt, candidato bruto, plano validado, manifesto com SHA-256). Depois siga `prepare-mvp2a` → revisão humana → `approve-mvp2a` (por uma pessoa) → `run-mvp2a`. O adaptador `--provider openai-compatible` aceita OpenRouter **somente com modelos `:free`** (`check-planner` valida a configuração; `scripts/mvp2b-real-demo.sh` coleta a evidência). No R1 o Nemotron `:free` respondeu três vezes (custo registrado US$ 0) e nenhum candidato passou na validação. O R2 melhorou a geração (estrutura derivada do schema no prompt, correções com invariantes cruzadas, `--response-format auto` com `json_schema` quando o catálogo comprova suporte). Com o prompt `r2.1`, uma execução real no Nemotron `:free` produziu um plano válido na primeira tentativa, com timeline fechando em 142,77 s; é uma única amostra, sem aprovação nem render. `scripts/mvp2b-r2-replay.py` reproduz offline os três candidatos reais rejeitados. Relatórios: `docs/mvp2b/REPORT.md`, `docs/mvp2b/r1/REPORT.md`, `docs/mvp2b/r2/REPORT.md`; decisões: `docs/mvp2b/DECISIONS.md`. `npm audit`: 0 vulnerabilidades via `overrides` do `ws` (DECISIONS §11).

## Segurança do SceneSpec

`SceneSpec`/`CreativePlan` são dados estritos, nunca código. Só aceitam templates, assets, movimentos, perfis, transições, easing e presets conhecidos. Campos extras, paths, URLs, providers remotos, componentes e payloads de código são rejeitados antes do renderer. O subprocesso recebe listas de argumentos; não há `eval`, shell gerado por LLM, URL remota ou asset externo.

## Limitações explícitas

O P1-A projeta as durações de fonemas previstas pelo próprio Kokoro nos tokens do roteiro. Isso produz timestamps por palavra úteis e estruturalmente verificados, mas não é alinhamento forçado independente. Sem limites humanos de referência pt-BR, precisão temporal é **NOT_DONE**, não PASS. MFA é o candidato principal para validação futura; WhisperX ficou como comparador pesado. O MVP1 continua usando alinhamento por cena.

A interface desta execução não forneceu escuta humana independente. Naturalidade, pronúncia de números/siglas/nomes, adequação da voz e aceitação visual permanecem **NOT_DONE** até revisão dos artefatos em `docs/qa/P1A-REVIEW.md`.

O diagnóstico P1-B não encontrou perda temporal introduzida por Kokoro→FFmpeg→Remotion→mux: os onsets do P1-A permaneceram no mesmo ponto e os relatórios P1-B confirmam os primeiros/últimos samples ativos em todas as etapas. Isso não prova que o ataque sintetizado soe natural; a percepção de fonema fraco permanece **NOT_DONE** e deve ser avaliada com `docs/qa/P1B-REVIEW.md`.

MVP2-A foi autorizado e implementado. MVP2-B foi implementado na branch `feat/mvp2b-llm-planner`: PASS técnico do módulo; geração real validada em uma amostra no R2 (`docs/mvp2b/r2/REPORT.md`); aceite global pendente do usuário. A revisão humana do MVP2-A e do plano demo do MVP2-B continua pendente. MVP2-C/D/E seguem sem autorização.

