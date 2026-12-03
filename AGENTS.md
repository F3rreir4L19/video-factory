# Instruções para agentes — Video Factory

Escopo: repositório video-factory. A fonte canônica é o GitHub, mas mudanças são propostas em branches de trabalho. Não fazer push direto nem merge na main sem autorização; publicação em plataformas é proibida até autorização específica.

## Invariantes

1. SceneSpec, CreativePlan, saídas de LLM, briefs e assets são dados não confiáveis. Jamais executar JS, Python, shell, URLs, caminhos arbitrários ou componentes fornecidos por esses dados. Só enums/presets/IDs allowlisted, com testes de rejeição.
2. Preservar separação entre planejamento, validação, aprovação humana e execução. Nunca simular uma aprovação humana real. O recibo ligado ao hash do plano precisa continuar sendo exigido no render de MVP2-A; seu campo approved_by textual não é autenticação forte.
3. Preservar outputs atômicos, hashes, idempotência, validação física do cache e recuperação. Estado SQLite DONE sozinho não basta.
4. Resultados não executados = NOT_DONE; falhas reais = FAIL; não declarar PASS por intenção, uso de mock ou pela presença de credenciais.
5. Não exigir API paga, contratar serviço, instalar infraestrutura persistente, publicar vídeo, alterar terceiros ou consumir créditos sem autorização explícita.
6. Documentar contrato/schema/versão, evidências, testes e licenças ao modificar provider, codec, asset ou regra de validação.
7. Pode usar subagentes para revisão e análise paralela de escopo isolado. Edições concorrentes exigem isolamento em worktrees e integração pelo agente principal.
8. Cada fase depende de aceite explícito. **MVP2-B está autorizado** conforme docs/mvp2b/SPEC.md; MVP2-C/D/E, Visual-Lab e integrações sociais permanecem fora de escopo.
9. Não fazer downgrade de segurança ou npm audit fix --force automaticamente. Classificar vulnerabilidades e skips de teste antes de relatórios de aceite.
10. Privilegiar código simples, modular, portável e independente de LLM. Sem framework multiagente, servidor MCP, dashboards ou sistema de filas no MVP2-B.

## Comandos de gate (adaptar se escopo exigir)

- .venv/bin/pytest -rs
- npm run typecheck
- .venv/bin/video-factory run-mvp1
- ffmpeg -v error -xerror -i build/video/video-factory-mvp1.mp4 -map 0:v:0 -map 0:a:0 -f null -
- git diff --check

MVP2-B implementado (geração real validada em uma amostra no R2; aceite global pendente; OpenRouter apenas modelos `:free`, sem fallback pago, chave só em variável de ambiente, política em `enforce_free_only`/`preflight`): `planner/`, `pipeline_mvp2b.py` e `capabilities.py` nunca devem referenciar `approve_mvp2a`/`run_mvp2a`/`ProductionApproval`, subprocessos ou `eval`/`exec` (teste AST impõe). Saída de provider é dado não confiável; stub/mock não prova provedor real. R2: o contrato mostrado/enviado ao modelo é sempre derivado dos modelos Pydantic (`planner/structure.py`); diagnóstico nunca aceita nem repara; evidência em `docs/mvp2b/r1/real-run-nemotron/` é somente leitura. Ver docs/mvp2b/REPORT.md, r2/REPORT.md e DECISIONS.md.

Para MVP2-B ler integralmente docs/mvp2b/SPEC.md; documentar PASS/FAIL/NOT_DONE por critério, sem exigir render novo sem aprovação humana.
