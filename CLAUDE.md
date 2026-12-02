# Claude Code — Video Factory

Leia e respeite **AGENTS.md** e, antes de executar MVP2-B, **docs/mvp2b/SPEC.md** integralmente. Estas instruções se somam aos contratos existentes do código, que prevalecem para os comportamentos reais.

## Projeto
- Ubuntu Server; Python 3.13 na .venv; Node 22; Remotion, Chromium, FFmpeg, Kokoro ONNX.
- Fonte canônica: README.md, ARCHITECTURE.md, ROADMAP.md, EVIDENCE.md, schemas/creative-plan-v2.schema.json, src/video_factory/models.py e library/assets/catalog.json.
- Não reescrever nem contornar os pipelines MVP1–MVP2-A; preserve validação, hashes, logs, cache, recuperação, allowlists e aprovação.
- OpenRouter free-only é o primeiro provedor externo autorizado para testes: leia o contrato no SPEC, não use modelos pagos e nunca registre chaves. O planejamento por LLM é apenas um operador opcional da Video Factory. Geração, validação, aprovação e renderização são fronteiras separadas.
- Não invente PASS, aprovação humana, acesso API ou resultados de testes.

## Tarefa atual
MVP2-B autorizado, conforme docs/mvp2b/SPEC.md. Não iniciar MVP2-C, publicação automática, analytics, visual-lab, MCP nem dashboard. Use branch de feature. Subagentes são permitidos para revisões isoladas, não para alterar arquivos em conflito.

## Comandos úteis
- .venv/bin/pytest -rs
- npm run typecheck
- .venv/bin/video-factory run-mvp1
- .venv/bin/video-factory prepare-mvp2a --plan fixtures/mvp2a-first-story.json
- npm audit

Antes de modificar dependências, classifique os alertas do npm audit. Não use npm audit fix --force sem análise. Faça commits locais de mudanças validadas. Push de branch/PR somente com autorização; não faça push direto nem merge na main.
