# Arquitetura

## Fluxo mínimo

```text
fixture JSON
   │ Pydantic v2 + schema v1 (extra=forbid, enums allowlisted)
   ▼
render-props.json ───────────────┐
   │                             │
   ├─ eSpeak NG pt-BR ── narration.wav
   ├─ alinhamento por cena ── captions.pt-BR.srt
   │                             │
   └──────── Remotion headless + Chromium ── mvp1-base.mp4
                                      │
                        FFmpeg H.264/AAC + mov_text
                                      ▼
                         video-factory-mvp1.mp4
                                      │
                 ffprobe + decode integral + frames 4/12/20 s
```

## Componentes

- `models.py`: contrato `SceneSpec` estrito e fechado. A camada de dados não referencia componentes React nem aceita código.
- `providers/`: protocolos de TTS, alignment e renderer; implementações atuais `EspeakNgTTS`, `SceneAlignment` e `RemotionRenderer`.
- `pipeline.py`: orquestra seis passos (`validate`, `tts`, `align`, `render`, `mux`, `qa`) com outputs atômicos, fingerprints e failpoint explícito.
- `state.py`: SQLite com estado mínimo de `run`, `step` e `artifact`. Um cache hit exige status `DONE`, cache key igual, arquivo existente, tamanho e SHA-256 iguais.
- `renderer/`: composição Remotion determinística com apenas três templates conhecidos.
- `qa.py`: contrato de mídia via ffprobe, decodificação completa com `-xerror` e amostras PNG em resolução integral.

## Idempotência e recuperação

O `run_id` deriva do SHA do fixture. Cada etapa tem fingerprint do conteúdo e versões/configurações relevantes. Outputs são escritos sob nome temporário e promovidos por rename no mesmo filesystem. Uma etapa só se torna `DONE` depois de todos os artefatos existirem e serem hashados. Se um artefato desaparece ou muda, a etapa e dependentes executam novamente; etapas independentes continuam válidas.

Falhas `RUNNING`/`FAILED` nunca são cache. `--fail-after STEP` encerra com código 75 depois de gravar o passo concluído, permitindo demonstrar retomada sem estado falso.

## Fronteiras e portabilidade

O Python conhece apenas a interface do renderer. Remotion roda por CLI headless e Chromium explícito, portanto a mesma composição é portável a Linux/VPS/Docker; esta fase não provisiona VPS. FFmpeg e Chromium são dependências do host. Assets visuais são CSS/SVG próprios e texto do fixture, evitando licenças de mídia externas.

Não há abstrações de fila, serviços, usuários, credenciais, rede de produção ou execução arbitrária; adicioná-las antes de uma necessidade real violaria o escopo do MVP1.

