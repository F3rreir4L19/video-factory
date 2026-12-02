# MVP2-B — relatório de aceite (2026-12-02)

Branch `feat/mvp2b-llm-planner`. Nenhum push, merge, publicação, API paga ou início de MVP2-C/D/E. Autoria dos commits: `Claude Code` (a VM não tinha identidade Git configurada e a config não foi alterada; reautorar com `git rebase --exec 'git commit --amend --reset-author --no-edit'` se desejado).

## Veredito global: **NÃO PASS — parcial (NOT_DONE no critério 1)**

O fluxo offline e todo o módulo estão implementados e testados, mas **não houve chamada real a um LLM**: não existe provedor viável e autorizado (ver `DECISIONS.md` §3). Testes com mock/stub não contam como integração real.

## Critérios (SPEC §6)

| # | critério | status | evidência |
|---|---|---|---|
| 1 | briefing → chamada **REAL** a LLM autorizada → plano validado | **NOT_DONE** | sem provedor local nem credencial; fluxo offline `manual-import` demonstrado; `llm_generated=false` no manifesto da demo |
| 2 | catálogo fundamentado nos recursos existentes, validado em testes | **PASS** | `capabilities.py`; 24 testes: determinismo, snapshot, schema↔catálogo↔fixture, e cada valor oferecido existe no renderer (`video.tsx`) |
| 3 | adaptador opcional modular, sem dependência de provedor nos processos existentes | **PASS** (código) / provedor real **NOT_DONE** | só biblioteca padrão; MVP1/2-A não importam `planner/`; testado só contra stub em loopback |
| 4 | rejeição segura de entradas inválidas e prompt injection; nenhuma execução arbitrária | **PASS** | 16 candidatos hostis, parse estrito, injeção só como dado cercado por delimitador com SHA, teste AST de ausência de execução, revisão adversarial com 7 correções |
| 5 | revisão/recibo humano indispensável para render de plano novo | **PASS** | nenhum caminho cria recibo; `run-mvp2a` sem recibo falha; `approvals/` inalterado após a demo |
| 6 | testes, typecheck, regressões, evidências; npm audit e skips triados | **PASS** | abaixo; `npm audit` mantém 6 HIGH classificados (decisão: sem mudança) |
| 7 | saídas, custos e comandos publicados na documentação, sem credenciais | **PASS** | este arquivo, `DECISIONS.md`, `demo/`; teste varre `src/docs/tests` por padrões de chave |
| 8 | nenhum avanço a MVP2-C/D/E, redes sociais ou infraestrutura | **PASS** | sem servidor, fila, banco, MCP ou dashboard |

Avaliações humanas de voz, narrativa, ritmo, captions e visual: **NOT_DONE** (não solicitadas, não simuladas). Originalidade do roteiro demo: declarada pelo autor do candidato; verificação humana **NOT_DONE**.

## Resultados medidos

| gate | resultado |
|---|---|
| `.venv/bin/pytest -rs` | **163 passed, 2 skipped** (165 testes: 56 anteriores + 109 novos). Skips: `test_generated_artifacts.py:75` (demos P1-B não gerados) e `:100` (comparação P1-C não gerada) — artefatos de `build/` ausentes, não regressão |
| `npm run typecheck` | **PASS** |
| `npm ci` (lockfile) | **PASS**, executado em cópia isolada (`package*.json`, `tsconfig.json`, `renderer/src`) para não arriscar o `node_modules` do renderer: 2,8 s, `package-lock.json` idêntico depois, `ws@8.21.0`/`remotion@4.0.548`, `tsc` PASS e os mesmos 6 HIGH na instalação limpa. O `node_modules` do projeto **não** foi reinstalado |
| `npm audit` | 6 HIGH, causa única `ws@8.21.0` (GHSA-37g9-w4hg-h9qr); `--force` = downgrade major do `@remotion/cli`; **sem alteração de dependências** (`DECISIONS.md` §8) |
| `run-mvp1` | **PASS** (61 s, pico 0,96 GB); MP4 SHA `7e1fb711…cc40f` |
| `ffmpeg -xerror` MVP1 | **PASS** |
| `run-mvp2a` (fixture já aprovado, recibo existente) | **PASS**, 9 etapas executadas na VM nova (445 s, pico 0,97 GB), 165,952 s; `ffmpeg -xerror` **PASS** |
| `git diff --check` | **PASS** |

Observação honesta: os SHA-256 dos MP4 desta VM (MVP1 `7e1fb711…`, MVP2-A `2203098c…`) **diferem** dos registrados em README/EVIDENCE (`204ec3c2…`, `cc856d83…`), embora as durações coincidam exatamente (165,952 s). O contêiner MP4 não é reproduzível bit a bit entre VMs/toolchains (ffmpeg 8.0.1 aqui); a comparação válida entre máquinas é duração/QA, não o SHA do MP4. Os hashes dos **planos JSON** são estáveis (`b6471709…` do fixture MVP2-A permanece o do recibo).

Custo incremental: **US$ 0** (zero chamadas de rede). Recursos: TTS Kokoro CPU ~66–72 s por plano de 14 cenas, pico ~0,73 GB; execuções sequenciais, nunca concorrentes.

## Demonstração (`docs/mvp2b/demo/`)

Briefing original pt-BR, 14 cenas, 370 palavras, `desired_duration_seconds=150`, audio-first −4 frames, só capacidades existentes. **O candidato foi escrito pelo agente de desenvolvimento e importado pelo fluxo manual; não é saída de provedor LLM nem teste de integração.**

| artefato | SHA-256 |
|---|---|
| `briefing.md` | `9a7b5a7d42c7d670cc4d9673b176e01473cccd13561bafa67058363aba031f30` |
| `candidate.json` (= `candidate.raw.txt` byte a byte) | `39ff32f46115df5d7b23cc4424f7103f3de6443d2b0d93e3e17e7945ae73bd7a` |
| `plan.validated.json` | `048e93129565563676d58145de2817302fcac310bb354c5621797c9e6aea22c2` |
| `manifest.json` | `79cc21eb3c05c02ce3046fc759341be2efbcec45aad610093cfcc7a762c56455` |

`prepare-mvp2a` sobre o plano retornou o mesmo `plan_sha256`. Estágio: `VALIDATED_NOT_APPROVED`; aprovação e revisão humana **NOT_DONE**; **não foi renderizado**.

Duração: só a fala bruta foi medida (`duration-measurement.json`): **132,95 s**; projeção do vídeo final ≈ 154 s (fala + 14 × 1,527 s de sobrecarga observada no fixture). A duração final do plano demo está **NOT_DONE** até existir render aprovado; a medição apoia, mas não prova, o intervalo 120–180 s.

## Reproduzir

```bash
.venv/bin/video-factory export-capabilities                      # docs/mvp2b/capabilities.json
.venv/bin/video-factory plan-mvp2b --briefing docs/mvp2b/demo/briefing.md \
  --provider manual-import --candidate docs/mvp2b/demo/candidate.json   # build/mvp2b/<run_id>/
.venv/bin/video-factory validate-mvp2b --plan docs/mvp2b/demo/plan.validated.json   # somente leitura
.venv/bin/video-factory prepare-mvp2a --plan build/mvp2b/<run_id>/plan.validated.json
# revisão humana; somente uma pessoa executa:
#   approve-mvp2a --plan <plano> --approved-by "Nome do revisor" ; run-mvp2a --plan <plano> --approval <recibo>

# provedor opcional (NÃO validado em integração real):
VF_PLANNER_BASE_URL=http://127.0.0.1:PORTA/v1 VF_PLANNER_MODEL=nome \
  .venv/bin/video-factory plan-mvp2b --briefing B.md --provider openai-compatible
```

Reexecução idêntica retorna `cache: HIT` (artefatos revalidados fisicamente); `--force` chama o provedor de novo. Falhas preservam diagnóstico em `build/mvp2b/<run_id>/manifest.json` e `attempts/`.

## Riscos residuais

1. Integração real com LLM nunca exercitada: o adaptador pode divergir de servidores reais (formatos, `response_format`, limites). Primeira execução real deve ser acompanhada.
2. Recibo de aprovação não autentica identidade (`DECISIONS.md` §6).
3. Estimativa de duração calibrada em duas amostras: apenas aviso.
4. 6 HIGH do `npm audit` aceitos (risco baixo no uso local); decisão do mantenedor sobre `overrides` do `ws` pendente.
5. Revisão de segurança foi feita por um modelo, não por auditor humano.
6. Qualidade de LLM em pt-BR para o contrato (soma das narrações = `full_script`, 120–180 s) desconhecida; a correção limitada a 2 tentativas pode não bastar.

## Próximos passos (dependem de decisão do usuário)

Disponibilizar provedor autorizado (ex.: servidor local compatível) para a chamada real; revisão humana e `approve-mvp2a` do plano demo antes de qualquer render; decidir sobre `overrides` do `ws`; push da branch/PR somente com autorização.
