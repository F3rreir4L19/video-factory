# Video Factory — MVP1 + P1-A local

Status verificado em 2026-11-30: **PASS técnico** para MVP1 e P1-A. Qualidade vocal, revisão visual humana e precisão temporal humana do P1-A continuam **NOT_DONE**. A extensão é local, não inicia MVP2 e não adiciona dashboard, VPS, n8n, agendador, publicação ou API paga.

## Resultados atuais

- P1-A: `build/video/video-factory-p1a.mp4`, SHA-256 `bca07b5c5a72b07c61c4fc7b932e88bcf3d3fb334b253975fdffdc52f08767e8`
- MVP1/eSpeak preservado: `build/video/video-factory-mvp1.mp4`
- ambos: 1080×1920, 30 FPS, 24,000 s, H.264 `yuv420p`, AAC 48 kHz e `mov_text` `por`
- P1-A: Kokoro ONNX local, 42 palavras, 100% de cobertura lexical estrutural e captions queimadas com destaque por palavra
- roteiro P1-A: `fixtures/p1a.json`; evidência detalhada: `EVIDENCE.md`

Reproduzir:

```bash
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
.venv/bin/pytest
npm run typecheck
```

Simular interrupção recuperável:

```bash
.venv/bin/video-factory run-mvp1 --fail-after align  # retorna 75 deliberadamente
.venv/bin/video-factory run-mvp1                     # retoma as etapas válidas
```

## Segurança do SceneSpec

`SceneSpec` é dado estrito, nunca código. Só aceita os templates `title_card`, `pan_zoom` e `callout`, na ordem do MVP, e os presets conhecidos definidos em `src/video_factory/models.py`. Campos extras, templates/presets desconhecidos e payloads de código são rejeitados pelo Pydantic v2 antes do renderer. O subprocesso recebe listas de argumentos; não há `eval`, shell gerado por LLM, URL remota ou asset externo.

## Limitações explícitas

O P1-A projeta as durações de fonemas previstas pelo próprio Kokoro nos tokens do roteiro. Isso produz timestamps por palavra úteis e estruturalmente verificados, mas não é alinhamento forçado independente. Sem limites humanos de referência pt-BR, precisão temporal é **NOT_DONE**, não PASS. MFA é o candidato principal para validação futura; WhisperX ficou como comparador pesado. O MVP1 continua usando alinhamento por cena.

A interface desta execução não forneceu escuta humana independente. Naturalidade, pronúncia de números/siglas/nomes, adequação da voz e aceitação visual permanecem **NOT_DONE** até revisão dos artefatos em `docs/qa/P1A-REVIEW.md`.

Não avançar para MVP2 sem aceite do proprietário.

