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

---

# MVP2-B-R1 — integração OpenRouter (free-only) e `ws`

Data: 2026-12-02. Escopo: `docs/mvp2b/r1/REPORT.md` (resultados medidos e veredito por critério).

## 10. Provedor autorizado e política free-only (atualiza §3)

OpenRouter passa a ser o primeiro provedor remoto autorizado, **somente com modelos `:free`** e **sem fallback pago**. Reutiliza o adaptador `openai-compatible`; não foi criado outro adaptador.

| controle | implementação | prova |
|---|---|---|
| só modelo explícito `<vendor>/<modelo>:free` em `openrouter.ai` | `enforce_free_only` no construtor; recusa ids pagos, o roteador `openrouter/free`, ids sem vendor e sufixos de roteamento (`:free:nitro`, `:nitro`, `:floor`) | 11 casos parametrizados + 3 mutações verificadas |
| preço zero comprovado antes de qualquer POST | `preflight()` lê o catálogo público (`GET /models`, **sem** `Authorization`) e exige todos os campos de `pricing` == 0 e `response_format` anunciado (se `json_mode`) | `generate()` bloqueia o POST se a prova falha; teste "paid listing blocks the POST" |
| sem fallback | payload leva um único `model`; nunca `models` nem `provider` | teste inspeciona o corpo enviado |
| custo observado | resposta com `usage.cost` > 0 vira `ProviderError` ("free-only policy violated"); `cost`, `response_model` e `latency_seconds` entram em `attempts[].provider_meta` | testes de custo zero/não zero |
| chave só do ambiente | nome da variável por `--api-key-env` (`OPENROUTER_API_KEY`); endpoint remoto sem chave falha **antes** da rede | teste sem chave: 0 chamadas |
| `--allow-remote` continua exigido | o hostname `openrouter.ai` não é um atalho de confiança; hosts parecidos (`openrouter.ai.evil.example`) caem na regra geral | teste de lookalike |

Erros HTTP agora são classificados sem repassar o corpo do servidor: 401 autenticação, **402 pagamento exigido (tratado como violação do free-only)**, 403, 404, 429 com `Retry-After` numérico limitado a 86 400 s, 5xx. Nenhum retry automático (limite de taxa e autenticação não são amplificados); só as ≤ 2 correções de JSON inválido continuam existindo. Erro dentro de resposta 200 (`{"error":…}`), `finish_reason=error` e `finish_reason=length` falham fechado e nunca chegam à validação.

`check-planner` valida a configuração sem gerar nada: com endpoint remoto e variável ausente retorna `NOT_READY` (exit 1), nunca PASS.

**Limite conhecido:** a política protege o cliente; não controla configurações da conta no lado do OpenRouter. O catálogo público é lido a cada execução real, mas uma mudança de preço entre o preflight e o POST só seria detectada pelo `usage.cost` da resposta.

## 11. `ws` — atualização via `overrides` (substitui a decisão de §8)

§8 deixou o `overrides` do `ws` como decisão pendente do mantenedor. O objetivo R1 pediu investigar em ambiente isolado e executar regressões antes de qualquer mudança definitiva.

Investigação em cópia isolada (`package*.json`, `tsconfig.json`, `renderer/src`; `node_modules` do projeto intocado): `overrides: {"ws": "8.23.1"}` → `npm audit` **6 HIGH → 0**, lockfile muda apenas o bloco do `ws` (8.21.0 → 8.23.1), `tsc` PASS, smoke Remotion (renderiza via DevTools/`ws` com o Chromium) PASS + `ffmpeg -xerror` PASS.

Aplicado no projeto somente depois disso: `npm ci` com o novo lockfile, `npm audit` 0, typecheck PASS, `run-mvp1` (render completo, 6 etapas em cache miss) + ffmpeg PASS e `run-mvp2a` (resultado em `docs/mvp2b/r1/REPORT.md`).

Desvio assumido: `@remotion/renderer@4.0.548` declara `ws` **fixado** em `8.21.0`; o override o substitui por 8.23.1 (mesma linha 8.x, só versões menores). O Remotion não validou essa combinação; a evidência é nossa (testes acima). Reversão: remover `overrides` de `package.json` e restaurar `package-lock.json` pelo git. O downgrade major sugerido por `npm audit fix --force` continua rejeitado. Reavaliar quando o Remotion publicar versão com `ws` corrigido e remover o override então.

## 12. Revisão independente do R1

Um subagente somente leitura revisou o diff não commitado. Achado **HIGH** reproduzido e corrigido: `enforce_free_only` e `preflight` comparavam o host por string, então `https://openrouter.ai./api/v1` (ponto final) e `https://openrouter。ai/api/v1` (U+3002, mapeado a `.` por IDNA) contornavam a política e permitiriam um modelo pago com a chave. Correção: host canônico (minúsculo, sem ponto final), subdomínios de `openrouter.ai` também governados e hosts não-ASCII recusados; testes de regressão para cada variante. Achados LOW também corrigidos, cada um com teste: `Retry-After` com dígitos não-ASCII/gigantes (`int()` levantava `ValueError` fora do handler), catálogo com formato inesperado (`data`, `supported_parameters`, `top_provider`), `pricing` booleano ou incompleto aceito como gratuito, `cost` string/negativo/`NaN` aceito (e `NaN` chegaria ao manifesto), booleanos contados como tokens, injeção por variáveis `VF_R1_*` no script (agora rejeitadas fora de `[A-Za-z0-9_./:@-]`) e extração do caminho do manifest ancorada em `diagnostics: build/mvp2b/<16 hex>/manifest.json`.

Não corrigido por decisão: `response_model` é registrado, não comparado com o modelo pedido (o OpenRouter pode devolver o slug sem `:free`; comparar geraria falso FAIL sem ganho de segurança, pois o controle é o `usage.cost`). Passar o valor da chave em `--api-key-env` (erro do operador) o exibiria na mensagem de `NOT_READY`; o nome da variável é validado como `[A-Z_][A-Z0-9_]*`, mas isso não impede colar uma chave maiúscula ali. Revisão por modelo, não auditoria formal.

---

# MVP2-B-R2 — confiabilidade estrutural da geração

Data: 2026-12-03. Resultados medidos em `docs/mvp2b/r2/REPORT.md`; evidência offline em `docs/mvp2b/r2/evidence/`.

## 13. Causas observadas nos três candidatos reais

| causa | evidência |
|---|---|
| o prompt não mostrava a estrutura do plano, só o catálogo de valores | tentativa 1 inventou `video.timing_mode`, `voice.profile/intent/emphasis`, `scenes[].motions` (nomes parecidos com chaves do catálogo: `timing_modes`, `motions`) e pôs `metadata`/`full_script` na raiz. A relação com o catálogo é inferência a partir dos nomes, não foi testada com o modelo |
| o teto de 20 erros era consumido por erros repetidos por cena | tentativa 1: 63 erros, 43 nunca enviados ao modelo, inclusive `metadata: Field required` |
| invariantes cruzadas só rodam com a estrutura inteira válida e param na primeira | `automatic` + `duration_seconds` nas 12 cenas ficou invisível nas 3 tentativas |
| dica de correção sem forma esperada | `Field required` / `valid dictionary` não diziam o que preencher |

## 14. Estrutura derivada do contrato (`planner/structure.py`)

O prompt deixa de despejar o catálogo e passa a levar um **esqueleto completo gerado de `CreativePlan.model_json_schema()`** (todas as propriedades; valores fixos literais; os demais como marcadores `⟦…⟧` com enum/faixa/padrão), as regras entre campos e os assets do catálogo. Um candidato que ainda contenha `⟦` ou `⟧` é **rejeitado** (validação mais estrita; sem isso, um marcador de texto livre como `project.title` passaria no contrato). `prompt_version` continua `mvp2b-creative-plan-v1` para não mudar o schema; o texto exato é identificado por `prompt.revision="r2"`, `prompt.sha256` e `response_schema_sha256` no manifesto.

## 15. Structured output (`response_format=json_schema`)

| modo (`--response-format`) | comportamento |
|---|---|
| `auto` (padrão) | `json_schema` só se o catálogo público anunciar `structured_outputs` **e** `response_format`; senão `json_object`. Hosts sem catálogo verificável: `json_object` |
| `json_schema` | exige a prova no OpenRouter (falha antes de qualquer POST); fora do OpenRouter é afirmação do operador. Sem fallback |
| `json_object` / `none` | como antes (`--no-json-mode` = `none`) |

Com `json_schema` no OpenRouter, o corpo leva `provider: {"require_parameters": true}`: só **restringe** o roteamento; continua um único `model` `:free`, sem lista `models`. Se a requisição em `auto` for recusada com HTTP 400/404/422, a próxima tentativa usa `json_object` (uma vez). A chamada recusada **conta no mesmo orçamento** (máximo 3 POSTs; com `--max-corrections 0` não há fallback). 401/402/403/429/5xx não acionam fallback. A documentação do OpenRouter não define o status dessa recusa; o conjunto 400/404/422 é escolha nossa.

Em 2026-12-03 o catálogo público (leitura sem chave, sem geração) anunciava `structured_outputs` e `response_format` para `nvidia/nemotron-3.5-super-vl:free`, com um único endpoint e preço zero. Depois, com chave de teste fornecida pelo usuário, duas execuções reais aceitaram `json_schema` + `require_parameters` (custo 0) e devolveram saídas conformes na primeira tentativa; isso é consistente com aplicação do schema, não prova dela (§19).

O schema enviado é derivado mecanicamente do contrato (todas as propriedades `required`, objetos fechados, `const`→`enum`, sem `title`/`default`) com **dois estreitamentos só de geração**: `video.timing.mode` sem `manual` e `scenes[].duration_seconds` obrigatoriamente `null`. O contrato, a validação e a importação manual continuam aceitando timing manual. Há **uma flexibilização deliberada**: `metadata.originality_declaration` vai como `boolean` simples, porque `const: true` faria o decodificador, e não o autor, produzir a afirmação; a validação local continua exigindo `true`, e o manifesto registra que a declaração não é verificada. A validação local é a única autoridade: o structured output é tratado como dica.

## 16. Correções: diagnóstico completo, sem reparo

As invariantes cruzadas do `CreativePlan` viraram funções puras em `models.py`, usadas pelo validador (mesma ordem, mesmas mensagens, JSON Schema idêntico) e por `planner/feedback.py`, que as avalia sobre o JSON bruto mesmo com a estrutura quebrada. Erros iguais por cena são agrupados (teto: 40 grupos; invariantes primeiro); cada grupo traz dica derivada do schema (forma esperada, campos permitidos, onde o campo pertence). Mensagens e dicas não ecoam valores do candidato; nomes de chaves desconhecidas só aparecem em `loc` se forem identificadores simples (`[A-Za-z0-9_]{1,40}`). O diagnóstico só roda **depois** da rejeição e não aceita nem altera nada. `models.py` entra na chave de cache da etapa `validate` dos pipelines; a invalidação se propaga em cascata (observado no MVP2-A: `tts` e seguintes refeitos como `upstream_regenerated`), então o próximo run completo refaz tudo.

Normalizações agora ficam registradas **por tentativa** (`attempts[].normalizations`, `attempts[].provenance_stamped`), inclusive nas rejeitadas. As únicas alterações feitas num candidato continuam sendo as de antes: remoção de uma cerca Markdown e carimbo de proveniência.

## 17. Determinístico × criativo (investigado; composição **não** adotada)

Candidatos: separar do LLM os campos cujo único valor legal é fixado pelo contrato (`width`, `height`, `fps`, `timing_strategy`, `visual_offset_frames`, `language`, `version` de assets etc.) e `full_script` (derivável das narrações).

Medido no replay: as 30 constantes estavam corretas nas tentativas 2 e 3; os 19 "ausentes" da tentativa 1 são o `version` de assets enviados como texto (erro de forma); `full_script` coincidia com as narrações nas três. **Compor esses campos no sistema não teria salvado nenhum candidato.** Os campos que faltaram (`video.background`, `narration_direction`, `default_transition`) têm muitos valores legais: preenchê-los seria decisão criativa tomada em silêncio.

Decisão: não montar planos no sistema. As constantes são fixadas na geração (literais no esqueleto, `enum` de um valor no schema enviado) e conferidas pela validação. Reavaliar composição explícita (com registro por campo) apenas se uma execução real mostrar falhas nesses campos. `originality_declaration` continua nunca escrito pelo sistema.

## 18. Revisões independentes do R2 (QA e segurança)

Dois subagentes somente leitura revisaram `86ffa49..f88df69`. O de QA comparou o validador antigo e o novo em 20 000 planos mutados: nenhuma diferença. Achados corrigidos, com teste de regressão:

| severidade | achado | correção |
|---|---|---|
| HIGH | `find_placeholders` copiava o caminho a cada nó: um candidato ≤ 256 KiB esgotava a memória, sem manifesto | caminhos encadeados, profundidade 8, teto de achados; bruto gravado **antes** de qualquer análise; falha do diagnóstico não perde o registro |
| MEDIUM | dicas geradas para todos os erros, reconstruindo o schema: até ~146 s por tentativa | schema em cache; dicas só para os grupos reportados (29 597 chaves: 0,05 s) |
| MEDIUM | structured output forçava `originality_declaration=true` | §15 |
| MEDIUM | **anterior ao R2:** `openrouter%2Eai` escapava da política free-only (urllib decodifica o host) | URL com `%`, espaço, controle ou `\\` é recusada; host restrito |
| MEDIUM | ênfases herdadas apontadas nas cenas, não no padrão de `video`; falso "overlap" com índices inválidos; cena não-objeto escondia as invariantes | corrigidos |
| LOW | surrogate isolado derrubava o manifesto; nomes de chave hostis iam ao prompt de correção; resposta gigante era reenviada | candidato com surrogate é rejeitado; chaves sanitizadas; reenvio omitido acima de 256 KiB |
| LOW | resposta que ecoasse a chave seria gravada (anterior ao R2); custo/preço gigante gerava `OverflowError` | resposta descartada; falha fechada |
| LOW | script real podia escrever dentro das evidências; formas citadas cortadas no meio; texto de fallback e prompt contraditórios | alvo precisa ser novo/vazio e fora de `r1/` e `r2/evidence`; limite 1600; textos corrigidos |

O revisor de segurança verificou `c3e6892`: seis achados e o `OverflowError` corrigidos; dois parciais, ambos anteriores ao R2, fechados em seguida com teste: surrogate em `finish_reason` ainda impedia o manifesto (agora só um token simples é registrado) e o descarte da chave ecoada podia ser contornado com escapes `\\uXXXX` ou pelo corte em 32 caracteres. Limite que permanece: uma chave **recodificada ou fragmentada** de propósito por um endpoint hostil não é detectável. Também ajustados: URL com colchetes malformada agora gera `PlannerError`. Uma revisão de `39bca22` confirmou essas correções sem regressões e apontou um resíduo muito baixo (chave configurada com espaço nas pontas escapava da detecção de eco) e uma falta de teste para o escape `\\/`; ambos fechados no commit seguinte (a chave é lida com `strip()`).

Mantidos por decisão (risco residual): o estado de fallback persiste numa mesma instância do provider (a CLI cria uma por execução); um 400/404 por outro motivo em `auto` seria tratado como recusa do schema e gastaria uma tentativa; recusa reportada dentro de um corpo HTTP 200 não aciona fallback; `pattern`/limites seguem no schema enviado e algum backend estrito pode recusá-los. Revisões por modelo, não auditoria formal.

## 19. Execuções reais e `r2.1`

A 1ª execução real (`r2/real-run/`) produziu um plano válido que o render recusaria: `max_scene_duration_seconds=12` com ~2,9 s de margens e pausas por cena; medindo a fala, as 12 cenas estouravam. O contrato permite o valor; o problema é de geração. `r2.1`: o schema enviado exige teto ≥ 20 (contrato continua 4–30), o esqueleto e as regras pedem teto ≥ 20, narrações de ~220 caracteres e margens curtas; o aviso de duração soma as margens do próprio plano, o retime audio-first e, no modo manual, respeita as durações declaradas (no fixture: 162,4 s estimados contra 165,95 s reais). É o terceiro estreitamento só de geração. A 2ª execução (`r2/real-run-2/`) validou na primeira tentativa e a timeline fechou em 142,77 s. Uma amostra; nenhum render.
