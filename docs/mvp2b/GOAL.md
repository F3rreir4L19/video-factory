# GOAL curto — Claude Code / Video Factory MVP2-B

Execute MVP2-B no repo /home/levi/video-factory, em branch de feature, conforme **CLAUDE.md**, **AGENTS.md** e **docs/mvp2b/SPEC.md** (leitura integral obrigatória antes de editar). Inspecione os contratos reais e preserve MVP1–MVP2-A.

Entregar briefing → planejamento por LLM opcional → CreativePlan 2.0 validado e revisável, catálogo de capacidades real, CLI reproduzível, provider modular e fluxo manual/offline de fallback. **Provedor real prioritário: OpenRouter apenas com modelos gratuitos (:free ou openrouter/free), conforme SPEC; sem fallback pago, chave em ambiente.** Ajustar metadados estritos somente se necessário e com testes de compatibilidade. Nunca tratar mock como LLM real, nem aprovar ou renderizar plano novo sem aprovação humana. Nenhuma API paga ou publicação.

Comece com preflight: git, pytest -rs, npm audit (seis HIGH reportadas), typecheck e verificação do ambiente. Implementar, testar segurança de entradas/credenciais, cache, regressões e documentação. Subagentes permitidos para frentes de revisão independentes, sem conflito de arquivos. Commits locais; push de branch somente autorizado; não mergear main.

Concluir com relatório por critério PASS/FAIL/NOT_DONE, SHA, arquivos, comandos, evidências, alertas e riscos. Se não houver provedor LLM real sem custo adicional, concluir o restante e registrar integração real como NOT_DONE. Não avançar MVP2-C/D/E.
