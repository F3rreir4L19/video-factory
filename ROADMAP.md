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

- [ ] Inspecionar contratos reais e realizar preflight na VM nova (pytest -rs, npm audit e classificação dos alertas).
- [ ] Expor catálogo de capacidades verdadeiro e versionado.
- [ ] Implementar interface mínima de planejador LLM e fluxo offline/manual; suporte a provedor real apenas quando disponível e autorizado, sem custo incremental obrigatório.
- [ ] Evoluir metadados de CreativePlan 2.0 somente quando necessário para briefings diferentes, com compatibilidade demonstrada.
- [ ] Gerar plano validado, preservando aprovações por hash e exigência humana para render final.
- [ ] Demonstrar chamada real ao provedor quando viável; caso contrário, registrar NOT_DONE explícito, nunca mock como PASS.
- [ ] PASS de testes, typecheck, regressões, segurança, evidências e relatório.
- [ ] Revisão humana do novo conteúdo continua separada do aceite técnico.

## Fases futuras — não autorizadas nesta etapa

- MVP2-C: pesquisa e checagem de conteúdo factual.
- MVP2-D: expansão de biblioteca visual, styles/characters/assets, com avaliação futura dos materiais externos.
- MVP2-E: validação integrada de produção criativa.
- MVP3: projetos, canais, filas e agendamento.
- MVP4: conectores com plataformas, métricas, tendências e publicação.
- MVP5: automação e operação orientada por agentes/feedback.

Não iniciar essas etapas sem autorização. Não contratar APIs, publicar ou adicionar infraestrutura de produção durante MVP2-B.
