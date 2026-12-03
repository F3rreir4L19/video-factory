# MVP2-B-R2 — confiabilidade da geração de CreativePlan 2.0 — relatório (2026-12-03)

Branch `feat/mvp2b-llm-planner`, base `86ffa49`. Sem push, merge, publicação, aprovação, render de plano novo ou início de MVP2-C.

## Veredito

**PASS técnico offline do R2. Integração com LLM real: continua NOT_DONE.**

O que está provado: a causa das três rejeições, e que o novo prompt, o novo feedback e o structured output fazem o que dizem contra testes e contra o catálogo público real. O que **não** está provado: que algum modelo real agora produza um plano válido. Nenhuma chamada de geração foi feita no R2 (não há `OPENROUTER_API_KEY` na VM restaurada).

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
| 3 | usar o schema real dos modelos, sem contrato duplicado | **PASS (offline)** | esqueleto, schema do provedor e dicas derivados de `CreativePlan.model_json_schema()`; invariantes são as mesmas funções do validador. Efeito sobre um modelo real: NOT_DONE |
| 4 | `json_schema` com suporte validado, `require_parameters`, fallback | **PASS (código e mock); aplicação pelo provedor NOT_DONE** | DECISIONS §15; preflight real sem chave em `r2/preflight/`: Nemotron anuncia `structured_outputs`, preço zero, modo planejado `json_schema` |
| 5 | feedback com erros estruturais e invariantes | **PASS (offline)** | tentativa 1: 63 erros → 24 grupos, nenhum omitido; tentativa 3: 4 problemas, antes 3. Textos em `r2/evidence/correction-after-attempt-0N.txt` |
| 6 | separar determinístico de criativo | **investigado; não adotado** | não teria salvado nenhum candidato (DECISIONS §17) |
| 7 | free-only, aprovação humana, limite de chamadas | **PASS** | ≤ 3 POSTs inclusive com fallback; um único modelo `:free`; teste AST intacto; `approvals/` inalterado |
| 8 | testes, documentação, evidências | **PASS** | este relatório |

O contrato audiovisual não mudou: `schemas/creative-plan-v2.schema.json` e `docs/mvp2b/capabilities.json` são idênticos aos da base. A validação ficou igual ou mais estrita (rejeita marcadores do esqueleto e surrogates isolados).

## Normalizações

Nada é reparado nem preenchido. As alterações que o sistema faz num candidato são as duas que já existiam, agora registradas **por tentativa**, também nas rejeitadas:

- remoção de uma cerca Markdown (`normalizations`): não ocorreu em nenhum dos 3 candidatos;
- carimbo de proveniência (`provenance_stamped`): no replay, só a tentativa 3 tinha objeto `metadata`; foram carimbados `planner`, `planner_version` e `created_date` (declarados pelo modelo: `chatgpt`, `1.0.0`, uma data de 2024). As tentativas 1 e 2 não tinham onde carimbar.

O que o **schema de geração** restringe (não é normalização, não afeta a validação): sem timing `manual` e `duration_seconds=null`. O que ele afrouxa: `originality_declaration` vai como booleano, para o decodificador não fabricar a afirmação.

## Gates medidos nesta VM

| gate | resultado |
|---|---|
| `.venv/bin/pytest -rs` | **326 passed, 2 skipped** (328 coletados; baseline antes do R2: 233 + 2). Skips: vídeos P1-B e diretório P1-C não gerados nesta VM |
| `npm run typecheck` | **PASS** |
| `npm audit` | **0 vulnerabilidades** |
| `run-mvp1` | **PASS**, 6 etapas em cache miss, 1:05, pico 1,07 GB; `ffmpeg -xerror` **PASS** |
| SHA do MP4 do MVP1 | `7e1fb711…`, diferente do histórico `204ec3c2…`. O commit base `86ffa49`, renderizado nesta VM numa worktree temporária, produz o **mesmo** `7e1fb711…`: a diferença não vem do R2 |
| `run-mvp2a --fail-after props` (fixture e recibo humanos já existentes) | validação, TTS, timing, áudio, alinhamento e props executados (4978 frames); interrupção simulada (exit 75), 1:15, pico 0,73 GB |
| render/mux/QA do MVP2-A | **NOT_DONE** de propósito (o objetivo proíbe render automático) |
| fluxo offline `manual-import` do demo, `validate-mvp2b`, `prepare-mvp2a` | **PASS**, parando em `VALIDATED_NOT_APPROVED` |
| `git diff --check` | **PASS** |

Medições do render, do typecheck e do `npm audit` feitas em `c3e6892`; depois dele só mudaram `planner/providers.py`, o script de replay, testes e documentação (pytest e replay repetidos).

Custo incremental: **US$ 0**. Rede usada: leituras públicas do catálogo do OpenRouter (sem chave) e da documentação; nenhuma completion.

## Revisão independente

Dois subagentes somente leitura (QA e segurança). Resumo e correções em DECISIONS §18. O mais grave era introduzido pelo próprio R2: um candidato hostil esgotava a memória no diagnóstico. Havia também um bypass **anterior** da política free-only (`openrouter%2Eai`). Corrigidos em `c3e6892` com testes de regressão. Uma verificação sobre esse commit apontou duas correções parciais (surrogate em `finish_reason`; eco da chave via escapes ou corte), fechadas em `39bca22`. A revisão de `39bca22` (correção e segurança) confirmou ambas, sem regressões, e achou um resíduo muito baixo (espaço nas pontas da chave) e uma lacuna de teste, fechados no commit final. Esse commit final, pequeno, tem apenas verificação própria: os testes novos falham contra o código anterior.

## Chamada real: por que ainda é necessária, e como fazer

Só uma execução real responde se o provedor aceita e aplica o schema e se o modelo passa na validação. A necessidade está demonstrada (os testes offline não podem responder isso), mas a execução está **bloqueada**: em 2026-12-03 `OPENROUTER_API_KEY` não existia no ambiente nem no shell de login, e `~/.config/video-factory/openrouter.env` não existia. Portanto **a melhoria de confiabilidade contra um modelo real não está demonstrada**. Quando você quiser (≤ 3 completions, modelo gratuito):

```bash
set -a; . ~/.config/video-factory/openrouter.env; set +a   # OPENROUTER_API_KEY fora do repositório
VF_R1_MODEL=nvidia/nemotron-3.5-super-vl:free VF_R1_EVIDENCE_DIR=docs/mvp2b/r2/real-run scripts/mvp2b-real-demo.sh
```

O script usa agora `--response-format auto` e `--max-output-tokens 32768` (a tentativa 1 gastou 15 591 dos 16 384 anteriores), só grava em diretório novo ou vazio e para em `VALIDATED_NOT_APPROVED`.

## Riscos residuais

1. Nenhuma geração real sob o R2. O backend pode ignorar o schema, ou recusar `pattern`/limites; em `auto` a recusa (400/404/422) cai para `json_object` e consome uma das 3 chamadas.
2. A documentação do OpenRouter não define o status da recusa: um 400/404 por outro motivo seria lido como recusa; recusa dentro de um corpo 200 não aciona fallback.
3. `originality_declaration` é afirmação do modelo, não verificada. Revisão humana continua obrigatória.
4. Duração é só estimativa heurística; os candidatos reais tinham 1959 caracteres, e o render impõe 120–180 s sobre o áudio real.
5. Qualidade narrativa, voz e visual: **NOT_DONE** (humano).
6. `prompt_version` do plano continua `mvp2b-creative-plan-v1`; o prompt R2 só é distinguível pelo manifesto (`revision`, hashes).
7. A alteração em `models.py` invalida em cascata o cache dos pipelines: o próximo `run-mvp2a` completo refaz tudo, inclusive o render. `build/` ficou com o estado interrompido em `props` e o MP4 anterior.
8. O estado de fallback persiste numa mesma instância do provider (a CLI cria uma por execução).
9. O recibo de aprovação continua sem autenticar identidade (DECISIONS §6).
10. O descarte de resposta que ecoa a chave não detecta uma chave recodificada ou fragmentada por um endpoint hostil.
11. Revisões feitas por modelo, não por auditor humano.

## Commits (locais)

| commit | conteúdo |
|---|---|
| `a0c9774` | evidência real original preservada |
| `f88df69` | R2: esqueleto derivado do schema, feedback, structured output, replay |
| `c3e6892` | correções das revisões de QA e segurança |
| `3b2a9fa` | relatório, preflight, documentação |
| `39bca22` | fechamento das duas correções parciais |
| seguinte | resíduo da última revisão e esta atualização |

A VM restaurada não tem identidade Git configurada; os commits do R2 usam `Claude Code <noreply@anthropic.com>` só por comando, sem alterar a configuração. Para reatribuir, antes de um push: `git rebase 86ffa49 --exec 'git commit --amend --no-edit --reset-author'` com a sua identidade.
