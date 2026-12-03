# Arquitetura

## Fluxos locais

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

P1-A é aditivo e usa o mesmo estado/renderer/mux/QA:

```text
fixture v1.1 ── validação estrita
      ├─ Kokoro ONNX CPU por cena ── WAV 48 kHz + durações de fonemas
      ├─ projeção fonema→token ── words.json + SRT + ASS
      └─ props com wordTimings ── Remotion (caption queimada) ── base MP4
                                                           │
                                      FFmpeg + mov_text SRT│
                                                           ▼
                                         video-factory-p1a.mp4
```

P1-B adiciona um plano temporal canônico antes de renderizar:

```text
fixture v1.2 ── validação estrita + capabilities
      ├─ Kokoro por cena, sem trim ── raw WAV + timings + direction report
      ├─ resolver timing ── timeline-plan.json (frames, fala, pausas, overlaps)
      ├─ compositor ── lead/pause + áudio + tail, sem crossfade de fala
      ├─ alinhamento deslocado pelo plano ── words.json + SRT + ASS
      └─ Remotion dinâmico ── cut/fade/slide/zoom/crossfade ── base MP4
                                                              │
                                       mux + QA de limites─────┘
                                                              ▼
                                      dois vídeos demonstrativos P1-B
```

P1-C é um runner experimental isolado. Ele reutiliza áudio, palavras, captions e composição do P1-B story. A timeline experimental move apenas `start_frame`/duração visual; `speech_start_frame`, WAV e timestamps de palavras permanecem idênticos. Captions são uma camada global independente das cenas visuais, permitindo que audio-first mostre a palavra sobre a cena anterior.

MVP2-A adiciona uma fronteira criativa antes do mesmo motor:

```text
briefing + prompt/schema ── LLM ou edição manual ── CreativePlan JSON não confiável
                                                     │
                         Pydantic 2.0 + catálogo─────┤ prepare
                                                     ▼
                                         plano validado + SHA-256
                                                     │ aprovação humana explícita
                                                     ▼
                                       recibo ligado ao hash do plano
                                                     │
              Kokoro → timeline audio-first → áudio/captions → Remotion procedural
                                                     │
                               mux + QA + decode─────┘
                                                     ▼
                                      candidato técnico MVP2-A
```

Geração criativa, validação, aprovação e execução são etapas separadas. Não existe provider remoto obrigatório nem código de LLM no renderer.

MVP2-B automatiza apenas a geração do candidato, de forma opcional e parando antes do recibo:

```text
briefing.md ── prompt (briefing = dado cercado) ── PlannerProvider ── texto bruto NÃO CONFIÁVEL
   (manual-import | openai-compatible)                │
        parse JSON estrito ── carimbo de proveniência ── CreativePlan + catálogo
                                                       ▼
            build/mvp2b/<run_id>/ plan.validated.json + manifest.json (hashes)  → VALIDATED_NOT_APPROVED
                                                       │  (prepare-mvp2a → revisão humana → approve-mvp2a → run-mvp2a)
```

O prompt e o schema opcional de structured output são derivados do JSON Schema do `CreativePlan` (`planner/structure.py`); a validação local é a única autoridade, e `planner/feedback.py` apenas explica rejeições, usando as mesmas invariantes de `models.py`.

Detalhes, limites e decisões: `docs/mvp2b/DECISIONS.md`.

## Componentes

- `models.py`: contratos v1.0, v1.1 e `P1BSceneSpec` v1.2 estritos e fechados. A camada de dados não aceita código.
- `providers/`: mantém `EspeakNgTTS`/`SceneAlignment` e adiciona `KokoroOnnxTTS`/`KokoroDurationAlignment`; o renderer continua `RemotionRenderer`.
- `pipeline.py`: orquestra seis passos (`validate`, `tts`, `align`, `render`, `mux`, `qa`) com outputs atômicos, fingerprints e failpoint explícito.
- `pipeline_p1a.py`: sete passos, adicionando `props` depois do alinhamento para incorporar os timestamps sem sobrepor outputs de outra etapa.
- `pipeline_p1b.py`: nove passos; separa TTS bruto, resolução temporal e composição de áudio para que duração e transições compartilhem a mesma timeline.
- `narration.py`: presets e declaração explícita das capacidades reais do Kokoro. Controles não suportados são relatados, não simulados.
- `timing.py`: quantização determinística em frames, recusa de truncamento e geometria de overlap.
- `state.py`: SQLite com estado mínimo de `run`, `step` e `artifact`. Um cache hit exige status `DONE`, cache key igual, arquivo existente, tamanho e SHA-256 iguais.
- `renderer/`: composição Remotion determinística com três templates conhecidos, duração por `calculateMetadata` e transições allowlisted feitas com `Sequence`, `interpolate` e `Easing` oficiais do core.
- `renderer/src/captions.tsx`: template reutilizável `karaoke-card-v1`, grupos de até 5 palavras/34 caracteres no fixture, margem lateral de 70 px e inferior de 104 px. Sem `wordTimings`, preserva a caption estática do MVP1.
- `qa.py`: contrato de mídia via ffprobe, duração contra timeline, decodificação completa com `-xerror` e amostras PNG em resolução integral.
- `audio_diagnostics.py`: compara limites ativos do WAV bruto, WAV composto e áudio decodificado do MP4; prova integridade temporal, não naturalidade perceptual.
- `experiments_p1c.py`: matriz allowlisted de vozes/perfis e três estratégias temporais, com outputs em `build/p1c-comparison/` e cache físico por variante.
- `pipeline_mvp2a.py`: valida catálogo/recibo, reutiliza as nove etapas do P1-B e exige duração real de 120–180 s.
- `library/assets/catalog.json`: registro fechado de assets procedurais próprios com versão, origem, licença e compatibilidade.
- `CreativePlan` 2.0: contrato aditivo de briefing, público, roteiro, cenas, intenções, assets, movimentos e proveniência.
- `renderer/src/video.tsx`: seis templates narrativos internos; o plano seleciona enums, nunca componentes.
- `capabilities.py`: catálogo de capacidades derivado dos contratos reais (sem segunda lista); snapshot em `docs/mvp2b/capabilities.json`.
- `planner/` e `pipeline_mvp2b.py`: fronteira de planejamento (provider texto→texto, parse estrito, carimbo de proveniência, ≤2 correções, artefatos atômicos/hashados, cache validado fisicamente). Nunca emite recibo nem renderiza.

## Idempotência e recuperação

O `run_id` deriva do SHA do fixture. Cada etapa tem fingerprint do conteúdo e versões/configurações relevantes. Outputs são escritos sob nome temporário e promovidos por rename no mesmo filesystem. Uma etapa só se torna `DONE` depois de todos os artefatos existirem e serem hashados. Se um artefato desaparece ou muda, a etapa e dependentes executam novamente; etapas independentes continuam válidas.

O modelo e as vozes Kokoro ficam em `.local-tools/kokoro/`, fora do Git. O provider valida os dois SHA-256 antes de qualquer inferência. O cache de TTS inclui roteiro, voz, velocidade, durações, hashes dos artefatos e fonte do provider.

Falhas `RUNNING`/`FAILED` nunca são cache. `--fail-after STEP` encerra com código 75 depois de gravar o passo concluído, permitindo demonstrar retomada sem estado falso.

## Fronteiras e portabilidade

O Python conhece apenas a interface do renderer. Remotion roda por CLI headless e Chromium explícito, portanto a mesma composição é portável a Linux/VPS/Docker; esta fase não provisiona VPS. FFmpeg e Chromium são dependências do host. Assets visuais são CSS/SVG próprios e texto do fixture, evitando licenças de mídia externas.

Não há abstrações de fila, serviços, usuários, rede de produção ou execução arbitrária. No MVP2-B existe uma fronteira `PlannerProvider` com adaptador opcional OpenAI-compatível (biblioteca padrão; chave só por variável de ambiente; endpoints fora do loopback exigem `--allow-remote` e https). Integração real exercitada no R2 com um modelo gratuito do OpenRouter (amostra mínima, `docs/mvp2b/r2/REPORT.md`).

