# MVP2-B-R2 — confiabilidade da geração de CreativePlan 2.0 — relatório (2026-12-03)

Branch `feat/mvp2b-llm-planner`, base `86ffa49`. Sem push, merge, publicação, aprovação, render de plano novo ou início de MVP2-C.

## Veredito

**R2: PASS técnico, com geração real demonstrada em amostra pequena.** Com o prompt final (`r2.1`), uma chamada real ao modelo gratuito `nvidia/nemotron-3.5-super-vl:free` produziu, na primeira tentativa, um CreativePlan 2.0 válido cuja timeline fecha com a fala medida. Estado do plano: `VALIDATED_NOT_APPROVED`. Aprovação, render e revisão humana: **NOT_DONE**.

Isso é **uma** execução com **um** briefing; não é uma taxa de sucesso.

| execução real | prompt | chamadas | validação | timeline com fala medida |
|---|---|---|---|---|
| R1 (antes do R2) | r1 | 3 | 0 de 3 válidas | não alcançada |
| R2, 1ª | r2 | 1 | válida | **recusada**: o modelo escolheu teto de 12 s por cena; as 12 cenas estouravam |
| R2, 2ª | r2.1 | 1 | válida | **fecha**: 142,77 s com ajuste audio-first, dentro de 120–180 |

## Evidência de entrada

`docs/mvp2b/r1/real-run-nemotron/`: presente; 8/8 arquivos conferem com `SHA256SUMS`; hashes dos três candidatos iguais aos do manifesto da execução. Estava fora do Git; foi commitada byte a byte (`a0c9774`, `.gitattributes -text`). Nenhum original foi alterado.

## Diagnóstico (reproduzido offline)

Os erros registrados nas três tentativas foram reproduzidos exatamente (`r2/evidence/replay.json`).

| tentativa | erros reais | o que o modelo recebeu | achado |
|---|---|---|---|
| 1 | 63 | 20 | 43 escondidos pelo teto, inclusive `metadata` ausente e `full_script` na raiz |
| 2 | 12 | 12 | `metadata` na raiz; blocos de `video` com tipo errado; `timing` sem `mode` |
| 3 | 3 | 3 | faltam `background`, `narration_direction`, `default_transition`; há ainda um 4º problema invisível |

Sonda **editada à mão, que não é saída da LLM nem plano validado**: acrescentando em memória os 3 blocos (copiados do fixture) à tentativa 3, surge `duration_seconds is only accepted in manual timing mode`; zerando também as 12 durações, o contrato deixa de acusar erros. Nenhum plano foi gravado. Isso mede a distância estrutural que faltava; não é integração.

Causas: o prompt mostrava o catálogo de valores, não a estrutura do plano (os nomes inventados lembram chaves do catálogo, mas essa ligação é inferência); erros repetidos por cena consumiam o teto; invariantes cruzadas só rodavam com a estrutura inteira válida.

## Missão

| # | item | status | como / evidência |
|---|---|---|---|
| 1 | reproduzir com os 3 candidatos sem alterá-los | **PASS** | `scripts/mvp2b-r2-replay.py`; testes em `tests/test_mvp2b_r2.py` |
| 2 | investigar prompt e exemplo estrutural | **PASS** | DECISIONS §13–14 |
| 3 | usar o schema real dos modelos, sem contrato duplicado | **PASS** | esqueleto, schema do provedor e dicas derivados de `CreativePlan.model_json_schema()`; invariantes são as mesmas funções do validador; 2 execuções reais válidas na 1ª tentativa |
| 4 | `json_schema` com suporte validado, `require_parameters`, fallback | **PASS** (fallback só com mock) | DECISIONS §15; nas 2 execuções reais o provedor aceitou `json_schema` + `require_parameters` e as saídas respeitam o schema (consistente com aplicação, não prova dela). Recusa real do schema não foi observada |
| 5 | feedback com erros estruturais e invariantes | **PASS (offline); não exercitado com modelo real** (nenhuma correção foi necessária) | tentativa 1: 63 erros → 24 grupos, nenhum omitido; tentativa 3: 4 problemas, antes 3. Textos em `r2/evidence/correction-after-attempt-0N.txt` |
| 6 | separar determinístico de criativo | **investigado; não adotado** | não teria salvado nenhum candidato (DECISIONS §17) |
| 7 | free-only, aprovação humana, limite de chamadas | **PASS** | ≤ 3 POSTs inclusive com fallback; um único modelo `:free`; teste AST intacto; `approvals/` inalterado |
| 8 | testes, documentação, evidências | **PASS** | este relatório |

O contrato audiovisual não mudou: `schemas/creative-plan-v2.schema.json` e `docs/mvp2b/capabilities.json` são idênticos aos da base. A validação ficou igual ou mais estrita (rejeita marcadores do esqueleto e surrogates isolados).

## Normalizações

Nada é reparado nem preenchido. As alterações que o sistema faz num candidato são as duas que já existiam, agora registradas **por tentativa**, também nas rejeitadas:

- remoção de uma cerca Markdown (`normalizations`): não ocorreu em nenhum dos 3 candidatos;
- carimbo de proveniência (`provenance_stamped`): no replay, só a tentativa 3 tinha objeto `metadata`; foram carimbados `planner`, `planner_version` e `created_date` (declarados pelo modelo: `chatgpt`, `1.0.0`, uma data de 2024). As tentativas 1 e 2 não tinham onde carimbar.

O que o **schema de geração** restringe (não é normalização, não afeta a validação): sem timing `manual`, `duration_seconds=null` e teto por cena de pelo menos 20 s (o contrato continua 4–30). O que ele afrouxa: `originality_declaration` vai como booleano, para o decodificador não fabricar a afirmação.

## Gates medidos nesta VM

| gate | resultado |
|---|---|
| `.venv/bin/pytest -rs` | **335 passed, 2 skipped** (baseline antes do R2: 233 + 2). Skips: vídeos P1-B e diretório P1-C não gerados nesta VM |
| `npm run typecheck` / `npm audit` | **PASS** / **0 vulnerabilidades** (nenhum arquivo Node mudou) |
| `run-mvp1` | **PASS**, 6 etapas em cache miss, 1:05, pico 1,07 GB; `ffmpeg -xerror` **PASS** |
| SHA do MP4 do MVP1 | `7e1fb711…`, diferente do histórico `204ec3c2…`. O commit base `86ffa49`, renderizado nesta VM numa worktree temporária, produz o **mesmo** hash: a diferença não vem do R2 |
| `run-mvp2a --fail-after props` (fixture e recibo humanos já existentes) | etapas até props executadas (4978 frames); interrupção simulada, 1:15, pico 0,73 GB |
| render/mux/QA do MVP2-A e de qualquer plano gerado | **NOT_DONE** de propósito |
| fluxo offline `manual-import`, `validate-mvp2b`, `prepare-mvp2a` | **PASS**, parando em `VALIDATED_NOT_APPROVED` |

`run-mvp1`, MVP2-A, typecheck e audit foram medidos em `c3e6892`; as mudanças posteriores são Python do planejador, testes e documentação (pytest e replay repetidos).

## Execuções reais (OpenRouter, free-only)

| | 1ª (`r2/real-run/`) | 2ª (`r2/real-run-2/`) |
|---|---|---|
| modo | `json_schema`, `require_parameters=true` | idem |
| `usage.cost` | 0 | 0 |
| latência | 77,9 s | 105,2 s |
| tokens (prompt / saída) | 2409 / 8929 | 2518 / 12204 |
| cenas / caracteres | 12 / 2062 | 10 / 1925 |
| SHA-256 do plano | `047034f6…ba7ba` | `23fc301b…2ae1d` |
| fala medida (Kokoro) | 140,65 s | 126,96 s |
| timeline | recusada (teto de 12 s) | 142,77 s |

Normalizações nas duas: nenhuma cerca Markdown; carimbo apenas de `planner`, `planner_version` e `created_date` (o modelo declarou `chatgpt`, `1.0.0` e uma data de 2024). Um teste confere que o plano validado difere da saída bruta só nesses campos. As medições (`r2/real-run*-measurement.json`) sintetizam a fala num diretório temporário e resolvem a timeline: **não são render**; alinhamento, composição de áudio, render, mux e QA desses planos não foram executados. O script de medição não foi versionado e as medições não entram nos `SHA256SUMS` das execuções; recalcular a partir dos segundos arredondados pode diferir em 1 frame.

A falha da 1ª execução levou ao `r2.1` (`1b01aa4`): a geração pede teto por cena ≥ 20 s e margens curtas (schema e prompt; **contrato e validação inalterados**), e o aviso de duração passou a somar as margens do próprio plano (antes apontava 2 cenas; eram 12).

Credencial: chave de teste fornecida pelo usuário, usada apenas por variável de ambiente (arquivo temporário 600 fora do repositório, apagado). Nenhuma string em formato de chave em `docs/`, `build/`, `src/`, `scripts/`, `tests/` ou `approvals/`. Ela foi colada na conversa e permanece no histórico local da sessão: **revogar no OpenRouter**.

## Revisão independente

Dois subagentes somente leitura (QA e segurança). Resumo e correções em DECISIONS §18. O mais grave era introduzido pelo próprio R2: um candidato hostil esgotava a memória no diagnóstico. Havia também um bypass **anterior** da política free-only (`openrouter%2Eai`). Corrigidos em `c3e6892` com testes de regressão. Uma verificação sobre esse commit apontou duas correções parciais (surrogate em `finish_reason`; eco da chave via escapes ou corte), fechadas em `39bca22`. A revisão de `39bca22` (correção e segurança) confirmou ambas, sem regressões, e achou um resíduo muito baixo (espaço nas pontas da chave) e uma lacuna de teste, fechados no commit final. `4498d3c`, pequeno, teve apenas verificação própria (os testes novos falham contra o código anterior). Depois das execuções reais, uma nova verificação de QA em `5140f7e` conferiu hashes, números, timelines e ausência de strings em formato de chave no repositório e no histórico, e achou: estimativa errada no modo manual, retime audio-first omitido, par de campos inconsistente na 2ª medição e dois trechos desatualizados aqui. Corrigidos no commit seguinte, que tem apenas verificação própria.

## Observações editoriais (não são aceite)

Leitura rápida do plano da 2ª execução: há incoerências de história (a abertura diz "sem roupa, sem moeda", depois um homem insere uma moeda; a explicação mistura temporizador e presença). Os contratos não medem isso. **A revisão humana é indispensável antes de qualquer aprovação.**

## Riscos residuais

1. Amostra mínima: 1 execução com o prompt final, 1 briefing, 1 modelo. Não há taxa de sucesso.
2. O ciclo de correção e o fallback de `json_schema` nunca rodaram contra o provedor real.
3. O modelo ainda pode escolher valores válidos que o render recusa (duração total fora de 120–180, margens longas); o aviso é heurístico e a validação não o bloqueia.
4. `originality_declaration` é afirmação do modelo, não verificada.
5. Qualidade narrativa, voz e visual: **NOT_DONE** (humano).
6. `prompt_version` do plano continua `mvp2b-creative-plan-v1`; a revisão do prompt só aparece no manifesto.
7. `models.py` mudou: o próximo `run-mvp2a` completo refaz tudo; `build/` ficou interrompido em `props` com o MP4 anterior.
8. A documentação do OpenRouter não define o status de recusa do schema (usamos 400/404/422); recusa dentro de um corpo 200 não aciona fallback; o estado de fallback persiste numa mesma instância do provider.
9. O descarte de resposta que ecoa a chave não detecta chave recodificada ou fragmentada.
10. O recibo de aprovação continua sem autenticar identidade (DECISIONS §6).
11. Revisões feitas por modelo, não por auditor humano.

## Commits (locais)

| commit | conteúdo |
|---|---|
| `a0c9774` | evidência real original preservada |
| `f88df69` | R2: esqueleto derivado do schema, feedback, structured output, replay |
| `c3e6892` | correções das revisões de QA e segurança |
| `3b2a9fa` | relatório, preflight, documentação |
| `39bca22` | fechamento das duas correções parciais |
| `4498d3c` | `strip()` da chave; registro do bloqueio anterior |
| `c02dcca` | evidência da 1ª execução real |
| `1b01aa4`, `8c41516` | `r2.1` e texto do replay |
| `5140f7e` | 2ª execução real, testes e documentação |
| seguinte | correções da verificação de QA sobre `5140f7e` |

A VM restaurada não tem identidade Git configurada; os commits do R2 usam `Claude Code <noreply@anthropic.com>` só por comando, sem alterar a configuração. Para reatribuir, antes de um push: `git rebase 86ffa49 --exec 'git commit --amend --no-edit --reset-author'` com a sua identidade.
