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

## Antes de qualquer MVP2

Requer aceite explícito do proprietário. Itens candidatos, não autorizados nesta fase:

- troca definitiva de voz ou modelo sem o review humano do P1-A;
- promover MFA/WhisperX a default sem gold set pt-BR;
- biblioteca de fixtures/templates adicionais;
- empacotamento Docker e benchmark em VPS;
- filas, dashboard, n8n, agendador ou publicação.

Não há compromisso de implementar esses itens, e nenhum deles deve entrar silenciosamente no MVP1.

