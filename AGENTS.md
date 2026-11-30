# Instruções para agentes

Escopo: somente este repositório `~/video-factory`. Git é local; não fazer push nem publicar.

Regras invariantes:

1. Não executar código, shell, componente, URL ou asset fornecido por SceneSpec/LLM. Expansões exigem enums/presets allowlisted e testes de rejeição.
2. Não adicionar API paga, credencial, modelo pesado, dashboard, VPS, n8n, agendador ou publicação no MVP1.
3. Preservar outputs atômicos, hashes de conteúdo e a validação física do cache; SQLite `DONE` sozinho nunca basta.
4. Critérios não verificados são `FAIL` ou `NOT_DONE`, nunca PASS por intenção.
5. Atualizar schema, ADR/licenças, testes e `EVIDENCE.md` quando mudar provider, versão, codec ou contrato.
6. Não avançar para MVP2 sem aceite explícito.

Checklist antes de commit:

```bash
.venv/bin/pytest
npm run typecheck
.venv/bin/video-factory run-mvp1
ffmpeg -v error -xerror -i build/video/video-factory-mvp1.mp4 -map 0:v:0 -map 0:a:0 -f null -
git diff --check
```

