# MVP2-B — decisões e contratos

Data: 2026-12-02. Escopo: `docs/mvp2b/SPEC.md`. Tudo abaixo descreve código real desta branch.

## 1. Fronteira e módulos

```text
briefing.md ──► prompt (briefing cercado como DADO) ──► PlannerProvider.generate()  ← única parte opcional/intercambiável
                                                              │ texto bruto NÃO CONFIÁVEL
                      parse JSON estrito ─► carimbo de proveniência ─► CreativePlan (pydantic, extra=forbid) ─► catálogo de assets
                                                              │
                          build/mvp2b/<run_id>/ {briefing, prompt, candidate.raw.txt, plan.validated.json, manifest.json}
                                                              │  (para aqui: VALIDATED_NOT_APPROVED)
              prepare-mvp2a ─► revisão humana ─► approve-mvp2a (pessoa) ─► run-mvp2a   ← rotas MVP2-A existentes, inalteradas
```

| arquivo | papel |
|---|---|
| `src/video_factory/capabilities.py` | catálogo de capacidades derivado dos modelos/schema/`catalog.json`/`narration.py` |
| `src/video_factory/planner/base.py` | `PlannerProvider` (Protocol), `PlanRequest`, `RawCandidate`, limites |
| `src/video_factory/planner/prompt.py` | prompt; briefing cercado por delimitador que embute o próprio SHA-256 |
| `src/video_factory/planner/providers.py` | `ManualImportProvider` (offline) e `OpenAICompatibleProvider` (opcional, stdlib) |
| `src/video_factory/planner/validation.py` | parse estrito, carimbo, erros sem eco de entrada, estimativa de duração (aviso) |
| `src/video_factory/pipeline_mvp2b.py` | orquestração, ≤2 correções, artefatos atômicos/hashados, cache fisicamente verificado |
| CLI | `export-capabilities`, `plan-mvp2b`, `validate-mvp2b` (somente leitura) |

Um teste por AST garante que esses módulos não referenciam `approve_mvp2a`, `run_mvp2a`, `ProductionApproval`, `subprocess`, `eval`, `exec` nem `os.system`.

## 2. Evolução mínima do CreativePlan 2.0 (SPEC §3.3)

`schema_version` continua `"2.0"`; a mudança é **aditiva/relaxante** apenas em proveniência. O schema JSON foi reexportado (`schemas/creative-plan-v2.schema.json`).

| campo | antes | agora | justificativa |
|---|---|---|---|
| `metadata.planner` | `manual_assisted/chatgpt/gemini/antigravity` | + `openai_compatible` | não reaproveita `chatgpt/gemini/antigravity`, que significam "humano colou o prompt no produto", não "adaptador de API rodou" |
| `metadata.prompt_version` | literal `mvp2a-creative-plan-v1` | + `mvp2b-creative-plan-v1` | prompt de MVP2-B é outro |
| `metadata.source_briefing` | literal `briefing/mvp2a-first-story.md` | literal legado **ou** `sha256:<64 hex>` | identificador opaco; nada lê esse valor de volta do disco |

**Não alterado:** `desired_duration_seconds` 120–180, `content_type`, `originality_declaration=true`, `extra=forbid`. Compatibilidade provada por testes: o fixture MVP2-A valida, e seu SHA-256 (`b6471709…642a`) ainda é o do recibo `approvals/mvp2a-first-story.approval.json`. Valores livres/paths/URLs em `source_briefing` são rejeitados (10 casos).

**Carimbo de proveniência (não se confia na autodeclaração do candidato):** o sistema sobrescreve `source_briefing` e `prompt_version`; para provedor automático também `planner`, `planner_version` e `created_date`; para importação manual, `planner=openai_compatible` é rebaixado a `manual_assisted`. O que mudou fica em `manifest.provenance_stamped` (valor declarado truncado a 120 caracteres). `originality_declaration` **nunca** é escrito pelo sistema: é afirmação do autor. O candidato bruto é preservado byte a byte.

## 3. Avaliação de provedores (SPEC §3.2)

Verificado nesta VM em 2026-12-02, sem rede e sem chamar o Claude Code recursivamente:

| opção | situação |
|---|---|
| Ollama / llama.cpp locais | não instalados (`command -v` vazio) |
| chaves de API em variáveis de ambiente | nenhuma (nomes verificados; valores nunca lidos) |
| serviço remoto | exigiria conta/cobrança: **não autorizado** |
| porta local 127.0.0.1:42663 | processo não identificado; não sondado |

**Conclusão: não há provedor LLM real viável e autorizado.** O adaptador `OpenAICompatibleProvider` existe e é coberto por testes contra um **stub HTTP em loopback** (mock): isso prova validação, limites, redação de segredo, timeout, recusa de redirect, retry limitado — **não** prova compatibilidade com nenhum servidor real. Integração real: **NOT_DONE**.

Requisitos para executar quando houver provedor: endpoint `/chat/completions` compatível; `--base-url`/`--model` (ou `VF_PLANNER_BASE_URL`, `VF_PLANNER_MODEL`); chave opcional na variável cujo **nome** vai em `--api-key-env` (padrão `VF_PLANNER_API_KEY`), nunca em arquivo versionado (`.env*`, `*.local.env`, `planner.local.json` estão no `.gitignore`). Endpoints fora do loopback exigem `--allow-remote` **e** https, justamente porque podem gerar custo.

## 4. Limites de segurança implementados

briefing ≤ 4000 caracteres, UTF-8 sem NUL; candidato ≤ 256 KiB; resposta HTTP ≤ 1 MiB com prazo total monotônico (não só por operação de socket); JSON estrito (chaves duplicadas, `NaN`/`Infinity`, aninhamento extremo e cerca Markdown sem fechamento rejeitados; cerca tratada em tempo linear, sem regex); ≤ 2 correções (3 chamadas no máximo); redirects recusados; proxy desativado em loopback; chave lida do ambiente só na chamada; corpo de erro HTTP e URL nunca entram em mensagens; mensagens de validação sem eco do valor recebido; qualquer exceção do provider vira manifesto `FAILED` com diagnóstico; um run `FAILED` remove artefatos de sucesso obsoletos e `attempts/` antigos; o cache valida caminhos (confinados ao diretório do run), hashes, tamanhos e coerência `run_id`/`plan_sha256`.

## 5. Revisão adversarial independente

Um subagente somente leitura revisou o commit `89848ca`. Sete achados foram reproduzidos e corrigidos com teste de regressão cada: ReDoS cúbico na regex da cerca Markdown (7,7 s com 4 000 linhas), exceções não capturadas sem manifesto `FAILED` (surrogate isolado, JSON profundo, porta inválida/HTTP malformado), artefatos de sucesso obsoletos após run falho, cache confiando no manifesto (escape de caminho), `planner` de adaptador autodeclarado em importação manual, `finish_reason` ilimitado + ausência de prazo total (o teste mostrou que `read()` ignorava o prazo; trocado por `read1`) e TOCTOU entre hash e leitura (arquivos agora lidos uma vez e hasheados pelos bytes lidos). Esta é uma revisão por modelo, **não** auditoria de segurança formal.

## 6. Limite do recibo de aprovação (SPEC §3.5)

`ProductionApproval.approved_by` é texto livre (`^[A-Za-z0-9_. -]{3,80}$`) e o recibo é só um JSON ligado ao SHA-256 do plano. **Não prova criptograficamente a identidade humana**; qualquer um com acesso ao shell pode emitir um. O MVP2-B não muda isso nem tenta fingir controle robusto. Garantias reais: o plano gerado nunca tem recibo; alterar um byte invalida o recibo; `run-mvp2a` sem recibo falha (`missing production approval`, testado).

## 7. Estimativa de duração (apenas aviso)

`estimate_duration` usa caracteres × s/caractere + sobrecarga por cena, calibrada em **duas** medições do Kokoro (fixture: 2202 caracteres → 144,57 s de fala → 165,952 s finais; demo: 2072 → 132,95 s). Palavras explicavam pior (divergência de 11,8% entre os pontos contra 2,3% por caracteres), então foram abandonadas. Duas amostras são evidência fraca: emite avisos, nunca bloqueia, e o render continua impondo 120–180 s sobre a duração real.

## 8. `npm audit` — classificação e decisão

`npm audit`: 6 HIGH, **uma causa raiz**: advisory GHSA-37g9-w4hg-h9qr (`ws` 8.0.0–8.22.2, esgotamento de memória por respostas pong ilimitadas). Instalado: `ws@8.21.0`, transitivo de `@remotion/renderer@4.0.548` (a versão mais recente do Remotion). Os outros cinco pacotes (`@remotion/cli`, `bundler`, `studio`, `studio-server`, `renderer`) só dependem dele.

- Alcance: `ws` é usado pelo Remotion (verificado em `@remotion/renderer/dist/esm/index.mjs`: `NodeWebSocketTransport`) como **cliente** do endpoint DevTools do navegador que o próprio renderer lança; o Remotion Studio, que também o usa, **não** é executado. Exploração exige um par WebSocket malicioso; aqui o par é o Chromium local renderizando composições procedurais próprias. O código novo do MVP2-B é Python e não usa Node nem `ws`.
- Correção oferecida: `npm audit fix --force` instalaria `@remotion/cli@3.0.23`, um **downgrade** de major (4.0.548 → 3.0.23) que quebraria o renderer. **Rejeitado.**
- Alternativa não adotada: `overrides` do `ws` para ≥ 8.22.3 (há 8.23.1) altera um grafo que o Remotion não validou e ampliaria o escopo de dependências sem exigência do MVP2-B.
- **Decisão: nenhuma mudança de dependência.** Risco residual aceito e documentado: baixo neste uso (render local offline). Condições: não expor o Remotion Studio na rede e reavaliar quando o Remotion atualizar o `ws`. Decisão do mantenedor pendente se quiser o `overrides`.

## 9. Skips de teste

Dois skips, ambos em `tests/test_generated_artifacts.py`: linha 75 (vídeos de demonstração P1-B não gerados) e linha 100 (diretório de comparação P1-C não gerado). Causa: artefatos de `build/` (ignorado pelo Git) inexistentes nesta VM; os testes são condicionais por design. Não são regressão e não têm relação com o MVP2-B. A spec citava 3 skips (relatório da migração); aqui há 2 desde o primeiro `pytest -rs` e **não investiguei a causa da diferença** (estado de `build/` na VM de origem não é conhecido). Para destravá-los: `run-p1b-demos` e `run-p1c-experiments`.
