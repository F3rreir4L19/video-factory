# VIDEO FACTORY — MVP2-B: contrato de implementação

**Situação:** AUTORIZADO PARA IMPLEMENTAÇÃO em 2026-12-02. Não implica autorização de custos, publicação, aprovação automática, mudança de arquitetura ou início do MVP2-C.

**Missão:** transformar briefing em um CreativePlan 2.0 estruturado, validado e revisável mediante integração modular com LLM, sem acoplar planejamento ao renderer. Preservar a fronteira: briefing → geração → validação → revisão humana/recibo → renderização.

## 1. Base real e fontes normativas

- Repositório: F3rreir4L19/video-factory, desenvolvimento no Ubuntu Server, Python 3.13, Node 22, Remotion e Kokoro ONNX.
- MVP1, P1-A/B/C e MVP2-A possuem evidências técnicas anteriores em README.md, ARCHITECTURE.md e EVIDENCE.md; não declarar aprovação subjetiva não realizada.
- Contrato existente: CreativePlan 2.0 em src/video_factory/models.py e schemas/creative-plan-v2.schema.json; catálogo em library/assets/catalog.json; CLI em src/video_factory/cli.py; validação e recibo em src/video_factory/pipeline_mvp2a.py.
- Os comandos prepare-mvp2a, approve-mvp2a e run-mvp2a já existem. NÃO duplicar nem reescrever essas rotas.
- Preferência humana audio-first = −4 frames para conteúdo narrativo; preservar defaults históricos, escolha de voz ainda provisória.
- Os modelos de linguagem são operadores opcionais; a Video Factory deve continuar funcionando sem acesso a qualquer LLM.

## 2. Preflight obrigatório e diagnóstico

Antes de editar código: verificar branch/HEAD e worktree; ler este documento, AGENTS.md, CLAUDE.md, ARCHITECTURE.md, ROADMAP.md e os contratos citados; executar testes iniciais.

O relatório de migração da VM mostrou Python 3.13.18, Node 22.23.5, typecheck PASS, MVP1 render/mux/QA PASS e 53 testes passando + 3 skips. Não tratar isso como regressão comprovada sem analisar os skips (usar pytest -rs). Render do MVP2-A na nova VM ainda precisa de confirmação. O npm ci reportou **seis vulnerabilidades HIGH**: executar npm audit, identificar origem, impacto, correção possível e registrar uma decisão explícita; não usar npm audit fix --force automaticamente nem ampliar escopo de dependências por conveniência. Se encontrar risco explorável relevante para o novo módulo, resolver ou bloquear com FAIL fundamentado.

Não ocultar ou maquiar FAIL/NOT_DONE.

## 3. Escopo funcional

### 3.1 Catálogo de capacidades legível por máquina

Expor, de modo determinístico, versões/IDs/limites realmente existentes de: templates e tipos de cena, movimentos, presets visuais, transições, recursos de legenda, vozes/perfis de narração, assets com suas licenças/versões, duração, resolução/FPS e demais opções válidas do CreativePlan 2.0.

Derivar de fontes reais (schema/modelos/catálogo); evitar segunda lista de capacidades divergente. Se o renderer não suportar um campo, reportar limitação ou rejeitar, não fingir suporte. Criar testes de consistência schema↔catálogo↔planejador.

### 3.2 Interface mínima de planejador

Introduzir uma fronteira pequena, tipada e testável para geração de candidato bruto a partir de briefing, capacidades e parâmetros explícitos. Manter o motor independente do provedor; sem framework de agentes, MCP, n8n, banco novo, fila, dashboard ou servidor HTTP de aplicação.

Disponibilizar ao menos um fluxo offline/manual que importa candidato produzido externamente e valida, sem alegar que isso é integração LLM automática. Implementar um adaptador REAL opcional apenas se houver acesso viável e autorizado, sem custos incrementais não aprovados. Avaliar provedores locais ou já autorizados e registrar autenticação, limites e requisitos. Uma assinatura de interface não garante acesso de API. Não embutir chaves; usar ambiente/configuração local ignorada pelo Git. Evitar chamar recursivamente o próprio Claude Code em sua sessão de desenvolvimento para simular um provedor real. Uma chamada real exige evidência rastreável e autorização do usuário caso haja cobrança/consumo significativo; testes mockados NÃO contam como validação de provedor real.

### 3.3 Primeiro provider real aprovado: OpenRouter free-only

**Autorização do usuário:** usar OpenRouter com modelos gratuitos para testes do MVP2-B, sem aquisição de créditos nem custo adicional. A chave deve ser fornecida pelo usuário, nunca solicitada pelo agente em texto de chat nem incluída em código/commit. Criação de conta/chave é ação do usuário. Endpoint oficial de chat: `https://openrouter.ai/api/v1/chat/completions`.

Implementar adaptador opcional OpenRouter com autenticação por variável de ambiente `OPENROUTER_API_KEY`, tempo limite e limites de tamanho configuráveis. A aplicação deve impor política **free-only fail-closed**: autorizar apenas IDs explícitos terminados em `:free` e, se apropriado, `openrouter/free`; nunca rotear automaticamente para modelo pago, nem ativar fallback pago por erro/quota/indisponibilidade. Verificar catálogo/preço e disponibilidade no momento da seleção; não confiar exclusivamente no sufixo se a API informar preço incompatível. Um modelo `openrouter/free` pode variar entre chamadas: registrar o modelo realmente utilizado e configurações, sem alegar reprodutibilidade da geração; a execução posterior do CreativePlan aprovado continua determinística.

Para uma primeira validação previsível, priorizar ID explícito de um modelo `:free` com contexto suficiente e suporte reportado a structured outputs. Validar em tempo real a lista de modelos e `supported_parameters` (e, quando necessário, capacidade do endpoint); escolher JSON Schema estrito quando suportado, ou JSON texto + Pydantic quando não suportado. Output do provedor sempre é não confiável, e JSON sintaticamente válido não substitui validação completa de CreativePlan/asset catalog. Testes negativos devem cobrir respostas truncadas, não-JSON, 429, 402, 401, 5xx, timeout, parâmetros estruturados não suportados, indisponibilidade e tentativa de fallback pago.

Limites oficiais observados em 2026-12-02 para variantes `:free`: 20 requests/minuto e 50 requests/dia sem compra de créditos; erros podem consumir cota. Planejar poucas chamadas por teste, sem retries agressivos. Limites podem mudar; verificar fonte oficial durante execução: https://openrouter.ai/collections/free-models .

Privacidade: não enviar dados reais de clientes, documentos confidenciais nem segredos. Provedores terceiros podem aplicar políticas próprias de retenção/treinamento; usar somente briefings ficcionais de teste e registrar política/provedor escolhido. Disponibilizar instruções para configurar chave com permissões restritas, armazenamento local seguro e exclusão de logs sensíveis. Atualizar .gitignore se houver uso de .env.

Aceite específico: ao menos uma requisição real bem-sucedida com um modelo gratuito identificado e CreativePlan validado, com registro de ID, latência e contagem de tokens quando disponível; sem render/aprovação automáticos. Se a chave não estiver configurada ou nenhum modelo adequado estiver disponível, registrar NOT_DONE para chamada real e entregar todas as etapas offline/testáveis sem falsas alegações.

### 3.3 Bloqueios reais do CreativePlan 2.0

A implementação atual não permite qualquer narrativa arbitrária sem ajustes: CreativeProject.desired_duration_seconds é 120–180; o campo metadata.source_briefing é Literal com valor fixo briefing/mvp2a-first-story.md; metadata.prompt_version também é literal fixo; e PlannerKind admite só manual_assisted/chatgpt/gemini/antigravity. Isso precisa ser tratado conscientemente, sem mascarar o bloqueio.

Para permitir briefings reais, é autorizado fazer **a menor evolução compatível necessária** em metadados/proveniência e enum de planejadores. Preferir identificador ou hash opaco, seguro e sem caminhos livres executáveis; não permitir leitura de paths fornecidos pelo modelo. Preservar validação e aceitação de todo fixture/recibo MVP2-A existente, documentar versão de schema e acrescentar testes de compatibilidade. Não flexibilizar o intervalo 120–180 nem tipo de conteúdo sem necessidade explícita. Não inventar equivalência entre provedor da LLM e campo planner preexistente: ajustar com justificativa e evidência.

### 3.4 Fluxo do usuário e CLI

Criar comandos CLI concisos para: receber briefing em arquivo/entrada; selecionar provedor configurado; gerar candidato; validar CreativePlan com o modelo existente e referências de catálogo; persistir JSON bruto e validado com hashes, metadados e mensagens de erro úteis; disponibilizar plano para revisão. O nome exato dos comandos deve seguir o CLI existente. O output de geração fica em build/ por padrão, não modifica fixtures aprovadas nem grava credenciais em Git.

É permitido um mecanismo de até 2 tentativas controladas de correção de JSON inválido, se realmente necessário, sem execução de código e sem substituir revisão humana. Em falha, preservar artefatos de diagnóstico sem segredos, registrar motivo e devolver erro. Não gerar conteúdo novo em execuções de validação somente leitura.

### 3.5 Fronteira de confiança e aprovação

Todo briefing, saída de LLM, URL referida, metadado ou texto são **dados não confiáveis**. Recusar campos extras, paths livres, código arbitrário, JS/Python/shell, componentes não permitidos, assets inexistentes, URLs remotas e tentativa de burlar limites; manter a allowlist e subprocessos com argumentos estruturados. Não executar instruções embutidas no briefing/roteiro. Limitar tamanhos, duração/quantidade de tentativas e exposição de erros; nenhum segredo em prompts, logs ou fixtures.

Separar geração/validação da emissão de recibos. Não invocar approve-mvp2a nem fabricar 'approved_by' como se fosse revisão humana. Recibos de teste sintéticos são admissíveis somente em testes isolados. Qualquer alteração no JSON continua invalidando o recibo pelo hash. O recibo atual tem identificador textual, **não prova criptograficamente a identidade humana**: documentar a limitação, não representar isso como controle de identidade robusto. Não iniciar render final de plano novo sem recibo emitido por pessoa de fato.

### 3.6 Demonstração mínima

Preparar briefing original em português do Brasil para história de 120–180 s, usando apenas capacidades existentes e audio-first, de acordo com CreativePlan 2.0. Não reduzir os limites de duração por conveniência. Registrar o briefing, o candidato bruto, o plano validado e os hashes. Render de novo plano somente após aprovação humana efetiva. Não aprovar automaticamente. Se não houver provedor LLM real autorizado, entregar o fluxo offline e registrar a integração real como NOT_DONE, sem chamar o MVP2-B inteiro de PASS.

## 4. QA e segurança

- pytest completo (com relatório dos skips) e npm run typecheck; npm audit com classificação e decisão; npm ci de lockfile, sem atualização indiscriminada.
- Testes: contrato e catálogo, saída válida/inválida, extra=forbid, rejeição de código/paths/URLs/assets, prompt injection como dados, limite de tentativas, falhas de rede/timeout, não vazamento de credenciais e ausência de aprovação implícita.
- Cache e provenance: inputs/outputs hashados, duplicação idempotente onde fizer sentido, artefatos atômicos e recuperáveis; não falsear cache HIT ou render.
- Regressões: MVP1 e MVP2-A preservados; smoke real do renderer se ambiente permitir; ffmpeg -xerror no MP4 executado.
- Registrar custo incremental (esperado zero), tempo, consumo aproximado de recursos se medido. VM com 10 vCPUs e 4–12 GB de RAM dinâmica: evitar renders concorrentes e testes pesados simultâneos.
- Não alterar modelos/schema por conveniência sem justificar compatibilidade, atualizar export e testes de regressão.
- PASS técnico de módulo offline não significa PASS de integração LLM real; avaliações humanas de voz/estética/narrativa permanecem NOT_DONE.

## 5. Trabalho e controle de mudanças

- Trabalhar em branch de feature própria a partir da especificação aprovada, sem alterar main diretamente. Commits claros; push SOMENTE da branch de trabalho mediante autorização e nunca merge automático. Se esta especificação estiver em branch docs, utilizá-la como base ou sincronizar após merge.
- Pode delegar a subagentes tarefas delimitadas de análise de contratos, segurança, testes, revisão de código ou documentação. Máximo recomendado de 2–3 frentes úteis; evitar vários subagentes alterando os mesmos arquivos; usar worktrees separados quando houver escrita paralela. O agente principal integra e valida tudo.
- Pode instalar dependências locais necessárias que sejam gratuitas e justificadas, sem alterar pacotes globais ou infraestrutura externa sem necessidade. Não introduzir APIs pagas, assinatura, token ou publicação sem autorização explícita.
- Registre decisões em docs/mvp2b/ e atualize README/ARCHITECTURE/ROADMAP/EVIDENCE/AGENTS conforme mudanças efetivas. Não adicionar documentação especulativa tratada como implementação.

## 6. Critérios de aceite

**PASS global exige todos os itens:**

1. Comando/fluxo reproduzível briefing → chamada REAL a LLM autorizada → CreativePlan 2.0 validado; ou, se indisponível, status global parcial/NOT_DONE com evidência clara.
2. Catálogo fundamentado nos recursos existentes, validado em testes.
3. Adaptador opcional modular sem dependência de provedor nos processos existentes.
4. Rejeições seguras de entradas inválidas e prompt injection; nenhuma execução arbitrária.
5. Revisão/recibo humano permanece indispensável para renderização de plano novo.
6. Testes, typecheck, regressões e evidências de código real; riscos do npm audit e skips triados.
7. Arquivos de saída, relatórios de custos e comandos de reprodução publicados na documentação da branch, sem credenciais.
8. Nenhum avanço a MVP2-C/D/E, integrações de mídias sociais ou mudanças de infraestrutura.

**Encerramento:** entregar SHA/branch, arquivos modificados, comandos, resultados PASS/FAIL/NOT_DONE por critério, bloqueios, riscos residuais e próximos passos. Se integração real for bloqueada, concluir honestamente o restante e não mascarar o bloqueio. Não declarar aceite subjetivo sem usuário.
