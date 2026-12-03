# Roadmap

## MVP1 — concluído

- [x] preflight Ubuntu/hardware/toolchain e licenças
- [x] smoke headless Remotion e gate headless Motion Canvas
- [x] ADR-0001 e renderer por provider
- [x] SceneSpec v1 estrito e schema JSON versionado
- [x] SQLite, JSONL, SHA-256, cache/no-op e outputs atômicos
- [x] TTS local pt-BR, alinhamento por cena, três templates e MP4 vertical
- [x] QA técnico, decodificação integral e inspeção visual de frames
- [x] interrupção/retomada e regeneração seletiva comprovadas
- [x] testes e commits Git somente locais

## P1-A — qualidade audiovisual

- [x] caminho Kokoro ONNX pt-BR opcional, CPU e local; três vozes comparáveis
- [x] eSpeak NG e comando `run-mvp1` preservados
- [x] timestamps por palavra com cobertura/ordem/limites validados e limitação declarada
- [x] SRT, ASS e captions queimadas com grupos e destaque por palavra
- [x] novo vídeo de referência e QA técnico integral
- [x] cache no-op, regeneração seletiva e retomada simulada
- [ ] escuta humana das quatro amostras e seleção de voz
- [ ] gold set humano pt-BR para aprovar precisão de limites temporais
- [ ] aceite visual humano do vídeo P1-A

## P1-B — direção narrativa, timing e transições

- [x] diagnóstico do início das frases sem evidência de trim/offset no pipeline antigo
- [x] `NarrationDirection` e capacidades explícitas, com cinco presets iniciais
- [x] modos `automatic`, `manual` e `narrative`, com margens e recusa de truncamento
- [x] transições allowlisted `cut`, `fade`, `slide`, `zoom` e `crossfade`
- [x] schema 1.2 aditivo e dois fixtures demonstrativos
- [x] dois vídeos, QA técnico, decode integral, cache/no-op, regeneração seletiva e retomada
- [x] cinco amostras de perfil e manifesto de controles aplicados/não suportados
- [ ] escuta humana cega dos perfis e ataques de frase
- [ ] aceite visual humano das transições e do ritmo dos dois demos

## P1-C — experimentos controlados

- [x] três vozes Kokoro com texto/velocidade idênticos
- [x] cinco perfis com `pf_dora` e voz constante
- [x] baseline, visual-first +200 ms e audio-first −150 ms configuráveis
- [x] captions independentes do cue visual e sincronizadas ao relógio de áudio
- [x] manifesto, relatório, instruções, QA e cache por variante
- [ ] escolha humana de voz
- [ ] escolha humana de perfil
- [x] escolha humana de posicionamento audiovisual: audio-first para histórias, sem alterar defaults históricos

## MVP2-A — primeira produção criativa assistida

- [x] contrato `CreativePlan` 2.0 e schema versionado, mantendo schemas históricos
- [x] prompt reutilizável para ChatGPT/Gemini/Antigravity
- [x] validação separada, recibo de aprovação por hash e execução recusando plano alterado
- [x] catálogo procedural com IDs, categoria, origem, licença, versão e compatibilidade
- [x] seis templates narrativos e seis movimentos/presets allowlisted
- [x] história original pt-BR com 14 cenas, 360 palavras e estrutura narrativa completa
- [x] vídeo 165,952 s, 1080×1920/30, Kokoro determinístico, captions e audio-first −4 frames
- [x] QA técnico, decode integral, cache no-op, corrupção física e retomada por failpoint
- [x] documentação, relatório técnico, evidência e checklist humano
- [ ] aprovação humana de voz, narrativa, ritmo, captions e visual do vídeo completo

## MVP2-B — autorizado para implementação (2026-12-02)

Especificação normativa: docs/mvp2b/SPEC.md.

- [x] Preflight na VM nova: pytest -rs (163 passed + 2 skips triados), typecheck, `npm audit` classificado (6 HIGH, causa única `ws`; sem mudança de dependências) — ver `docs/mvp2b/DECISIONS.md`.
- [x] Catálogo de capacidades verdadeiro e determinístico (`export-capabilities`), com testes schema↔catálogo↔renderer.
- [x] Interface mínima de planejador, fluxo offline `manual-import` e adaptador opcional OpenAI-compatível (somente stub em loopback).
- [x] Evolução mínima de proveniência do CreativePlan 2.0 (`openai_compatible`, `mvp2b-creative-plan-v1`, `source_briefing` por hash) com compatibilidade demonstrada.
- [x] Plano demo validado (`docs/mvp2b/demo/`), sem recibo e sem render.
- [x] Chamada real bem-sucedida a um provedor LLM (R2). Histórico R1: OpenRouter free-only autorizado e configuração provada contra o catálogo real, mas sem `OPENROUTER_API_KEY` no ambiente (só 401 real com chave falsa). Mock/stub nunca contam como PASS. Ver `docs/mvp2b/r1/REPORT.md`.
- [x] Testes, typecheck, regressões MVP1/MVP2-A, segurança e relatório (`docs/mvp2b/REPORT.md`).
- [x] R1 real (Nemotron `:free`): 3 respostas, nenhuma válida; evidência preservada em `docs/mvp2b/r1/real-run-nemotron/`.
- [x] R2 (offline): causas reproduzidas, estrutura derivada do schema, feedback completo, structured output com prova de suporte, revisões de QA/segurança (`docs/mvp2b/r2/REPORT.md`).
- [x] Geração real sob o R2: plano válido na 1ª tentativa e timeline fechando (`r2/real-run-2/`, uma amostra).
- [ ] **NOT_DONE:** taxa de sucesso em várias execuções, ciclo de correção real, render de plano gerado.
- [ ] Revisão humana do novo conteúdo e aprovação/render do plano demo: **NOT_DONE** (separado do aceite técnico).

Status global MVP2-B: PASS técnico; geração real demonstrada em uma amostra; aceite global e revisão humana pendentes.

## Fases futuras — não autorizadas nesta etapa

- MVP2-C: pesquisa e checagem de conteúdo factual.
- MVP2-D: expansão de biblioteca visual, styles/characters/assets, com avaliação futura dos materiais externos.
- MVP2-E: validação integrada de produção criativa.
- MVP3: projetos, canais, filas e agendamento.
- MVP4: conectores com plataformas, métricas, tendências e publicação.
- MVP5: automação e operação orientada por agentes/feedback.

Não iniciar essas etapas sem autorização. Não contratar APIs, publicar ou adicionar infraestrutura de produção durante MVP2-B.
