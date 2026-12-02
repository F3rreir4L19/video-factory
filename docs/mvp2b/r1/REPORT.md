# MVP2-B-R1 — integração real com LLM (OpenRouter, free-only) — relatório (2026-12-02)

Branch `feat/mvp2b-llm-planner`, base `043cf72`. Nenhum push, merge, publicação, render de plano novo, aprovação ou início de MVP2-C/D/E.

## Veredito global: **NÃO PASS — NOT_DONE no critério 1 (chamada real bem-sucedida)**

Tudo que não depende de uma chave foi implementado e provado, inclusive contra o servidor **real** do OpenRouter. Mas **nenhuma geração real com um modelo foi executada**, porque `OPENROUTER_API_KEY` não existe no ambiente desta VM (verificado em shell não interativo e de login; só o nome da variável foi consultado, nunca um valor). Sem chave, a única resposta possível do provedor é 401. Não foi usado mock, outra chave, nem o próprio Claude Code como provedor. O CreativePlan 2.0 **gerado por LLM real** e a latência/tokens de uma geração real são, portanto, **NOT_DONE**.

## Critérios do objetivo R1

| # | critério | status | evidência |
|---|---|---|---|
| 1 | briefing → LLM real → CreativePlan 2.0 validado, com modelo/parâmetros/latência/tokens/hashes | **NOT_DONE** | sem chave. Pronto para executar: `scripts/mvp2b-real-demo.sh` (abaixo) |
| 2 | OpenRouter, só modelo gratuito, sem fallback pago, credencial só do ambiente | **PASS** (política e config) | `DECISIONS.md` §10; `evidence/preflight-no-key.err`: catálogo público real prova `google/gemma-4-31b-it:free` com `pricing` prompt=completion=0, `response_format` suportado, contexto 262 144, saída máx. 32 768 |
| 3 | reutilizar o adaptador `openai-compatible`, sem outro adaptador | **PASS** | nenhum adaptador novo; só endurecimento + `check-planner` |
| 4 | falha de autenticação | **PASS com servidor real** | `evidence/auth-failure-fake-key/`: chave falsa → HTTP 401 real, manifesto `FAILED`, 1 chamada, chave ausente de todos os arquivos |
| 5 | rate limit, timeout, resposta inválida, truncamento | **PASS só com mock** | 429/402/403/404/5xx classificados, timeout, JSON inválido (≤ 2 correções = 3 chamadas), `finish_reason=length`/`error`, erro em corpo 200, custo ≠ 0. **Não** observados em servidor real |
| 6 | segurança preservada | **PASS** | revisão independente: 1 HIGH + 8 LOW corrigidos com teste (§12); teste AST (sem subprocess/eval/approve/run) intacto; `approvals/` inalterado; nenhum recibo criado |
| 7 | `ws` investigado em isolamento e regredido | **PASS** — aplicado | `DECISIONS.md` §11; `npm audit` 6 HIGH → 0 |
| 8 | contratos anteriores preservados | **PASS** | abaixo |
| 9 | sem avanço a MVP2-C/D/E, sem infraestrutura | **PASS** | só biblioteca padrão; sem servidor, fila, banco |

## Gates medidos

| gate | resultado |
|---|---|
| `.venv/bin/pytest -rs` | **235 passed, 0 skipped** (165 anteriores + 70 novos). Os 2 skips do relatório anterior não ocorrem: os artefatos de `build/` agora existem nesta VM |
| `npm run typecheck` | **PASS** |
| `npm audit` | **0 vulnerabilidades** (antes: 6 HIGH, `ws@8.21.0`) |
| `run-mvp1` | **PASS**, render completo (6 etapas em cache miss), 1:56, pico 1,23 GB; MP4 SHA `204ec3c22bcf…7e2d` = o registrado em README/EVIDENCE |
| `ffmpeg -xerror` MVP1 | **PASS** |
| `run-mvp2a` (fixture e recibo humanos já existentes) | **PASS**, 165,952 s, 13:59 (concorrente com outras tarefas), pico 1,05 GB; MP4 SHA `cc856d83…d8a6` = o registrado; `ffmpeg -xerror` **PASS** |
| `git diff --check` | **PASS** |

Observação: o relatório anterior registrou SHAs de MP4 diferentes nesta VM (`7e1fb711…`, `2203098c…`); nesta execução, após `npm ci`, os SHAs coincidem com os históricos. Não investiguei a causa da divergência anterior; registro apenas os dois fatos.

Custo incremental: **US$ 0** (nenhuma geração; uma requisição 401 e leituras do catálogo público).

## Como obter a evidência real (uma execução, ≤ 3 chamadas)

A chave nunca deve aparecer no texto do comando. Guarde-a **fora do repositório** e exporte ao executar:

```bash
install -m 600 /dev/null ~/.config/video-factory/openrouter.env   # crie o arquivo; edite: OPENROUTER_API_KEY=...
set -a; . ~/.config/video-factory/openrouter.env; set +a
.venv/bin/video-factory check-planner --base-url https://openrouter.ai/api/v1 --allow-remote \
  --api-key-env OPENROUTER_API_KEY --model google/gemma-4-31b-it:free     # PASS só com chave + preço zero
scripts/mvp2b-real-demo.sh      # preflight + 1 geração (≤ 2 correções) + validate + prepare; evidência em docs/mvp2b/r1/real-run/
```

O script usa `--max-output-tokens 16384 --temperature 0.4 --timeout 300 --force`, para na etapa `VALIDATED_NOT_APPROVED`, nunca chama `approve-mvp2a`/`run-mvp2a` e grava manifesto (modelo, parâmetros, latência, tokens, `cost`, hashes), tentativas e `SHA256SUMS`. Contas OpenRouter sem créditos têm limites diários baixos nos modelos `:free`; um 429 será registrado como tal, sem retry automático.

## Riscos residuais

1. **Integração real nunca exercitada com sucesso**: formato real de `response_format`/`usage` pode divergir; o modelo gratuito pode não cumprir o contrato (soma das narrações = `full_script`, 120–180 s) em ≤ 3 tentativas.
2. A política free-only protege o cliente; não controla configurações da conta OpenRouter. Mudança de preço entre preflight e POST só seria vista pelo `usage.cost`.
3. `ws@8.23.1` contraria o pin exato `8.21.0` do Remotion; validado por typecheck, smoke, MVP1 e MVP2-A, mas não pelo upstream (§11).
4. Recibo de aprovação continua sem autenticar identidade (§6); revisão humana do plano demo e do render continua **NOT_DONE**.
5. Revisão de segurança feita por modelo, não por auditor humano.
6. Rate limit, timeout e truncamento só foram exercitados com mock/stub.
