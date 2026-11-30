# Video Factory — MVP1 local

Status verificado em 2026-11-30: **PASS** para o MVP1. A CLI gera localmente um MP4 vertical de 24 segundos com três cenas allowlisted, TTS pt-BR, legendas visíveis e stream de legenda incorporado. Não há dashboard, VPS, n8n, agendador, publicação nem API paga.

## Resultado atual

- MP4: `build/video/video-factory-mvp1.mp4`
- resolução/FPS/duração: 1080×1920, 30 FPS, 24,000 s
- streams: H.264 `yuv420p`, AAC 48 kHz estéreo, `mov_text` com idioma `por`
- SHA-256 verificado: `fb4aead523c05d361eefc20c12d8bd3a1553756c974c3c075e3a71fe19b5b4b9`
- roteiro: `fixtures/mvp1.json`
- evidência detalhada: `EVIDENCE.md`

Reproduzir:

```bash
ffplay -autoexit build/video/video-factory-mvp1.mp4
# ou
mpv build/video/video-factory-mvp1.mp4
```

## Bootstrap sem sudo

Requisitos do host: Ubuntu, Python 3.12+, Node 22+, npm, FFmpeg/ffprobe, Chromium, `apt` e `dpkg-deb`. O script cria `.venv`, instala os pacotes travados e, se necessário, extrai o binário Ubuntu do eSpeak NG em `.local-tools/` sem alterar o sistema.

```bash
./scripts/bootstrap-local.sh
```

Nenhuma chave, assinatura ou API é necessária. O download inicial dos pacotes usa somente os repositórios Ubuntu, PyPI e npm; o render posterior é local.

## Executar

```bash
.venv/bin/video-factory run-mvp1
```

A saída JSON informa etapas executadas, cache hits, SHA e caminhos absolutos. Execuções idênticas não modificam o MP4. Estado recuperável fica em `build/state.sqlite3`; cada invocação escreve um JSONL separado em `build/logs/`.

Comandos úteis:

```bash
.venv/bin/video-factory show-state
.venv/bin/video-factory export-schema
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

## Limitação explícita

O alinhamento é por trecho/cena (0–8, 8–16, 16–24 s), não por palavra. O TTS local eSpeak NG é inteligível, porém robótico. A trilha foi verificada por provider/voz pt-BR, duração, volume, silêncios e decodificação; a interface desta execução não permitiu escuta humana independente. Veja `EVIDENCE.md` antes de tratar qualidade vocal subjetiva como aprovada.

Não avançar para MVP2 sem aceite do proprietário.

