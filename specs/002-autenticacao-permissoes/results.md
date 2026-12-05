# Resultados — 002 Autenticação, autorização e busca com permissão

| Campo | Valor |
|---|---|
| Spec / plano | [spec.md](spec.md) (aprovada v1) · [plan.md](plan.md) (v1, §7 revisto na T10, §2.11/§5 revistos na T21) |
| Branch | `feat/002-autenticacao-permissoes` |
| Ambiente | Windows 10, Docker Desktop (Engine 29.8), `docker compose` local, `FAKE_LLM=true`, sem chave de API |
| Data | 2026-12-04 |

## 1. Resumo

- **Identidade só do token, negar por padrão:** o backend é *resource server* JWT (Keycloak 26.7.3). Todo
  endpoint exige token; papel único e equipes vêm das claims; `customerId`/`reviewerId` enviados pelo cliente
  são ignorados. A matriz 7 endpoints × 8 perfis de ator passa sem Postgres, RabbitMQ nem Keycloak.
- **Busca com permissão na consulta:** `access_tags` nos metadados, filtro aplicado no vetor e no lexical antes
  da fusão, a partir do contexto fixado pelo backend na abertura. **0 vazamentos** na avaliação (3 modos × 2
  escopos), no grafo completo (testes com mutação) e na stack real (E2E com controle positivo).
- **Sem regressão da 001:** no escopo cliente, as 48 consultas da 001 têm posições **idênticas** nos 3 modos.
- **Latência da API:** p95 21,40 ms → **26,27 ms** (meta ≤ 41,40 ms).
- **Logs:** nenhum token, cabeçalho, senha, marcador nem texto de chamado em nenhum serviço depois do fluxo
  completo; eventos de segurança presentes com motivo.

## 2. Avaliação da recuperação (V4, CA-29, R9)

Comando: `python -m evals.run_retrieval_eval --scope <escopo>` (51 consultas: as 48 da 001 + q49–q51, que
pedem conteúdo restrito). JSON: [`002-fake-cliente.json`](../../ai-service/evals/results/002-fake-cliente.json),
[`002-fake-staff.json`](../../ai-service/evals/results/002-fake-staff.json).

**Escopo cliente** (só PÚBLICO; é o escopo que reproduz a 001 — plano §7 revisto na T10):

| modo | hit@1 | hit@3 | hit@5 | MRR@5 | lat. p95 | vazamentos |
|---|---|---|---|---|---|---|
| vector | 0,039 | 0,216 | 0,333 | 0,133 | 8,0 ms | 0 |
| lexical | 0,667 | 0,804 | 0,863 | 0,741 | 6,7 ms | 0 |
| hybrid | 0,216 | 0,549 | 0,765 | 0,399 | 14,6 ms | 0 |

**Escopo staff** (todas as tags; informativo):

| modo | hit@1 | hit@3 | hit@5 | MRR@5 | lat. p95 | vazamentos |
|---|---|---|---|---|---|---|
| vector | 0,039 | 0,196 | 0,392 | 0,136 | 13,5 ms | 0 |
| lexical | 0,706 | 0,863 | 0,922 | 0,786 | 9,9 ms | 0 |
| hybrid | 0,196 | 0,588 | 0,725 | 0,388 | 33,9 ms | 0 |

**Não regressão:** comparação consulta a consulta do escopo cliente com `fake-run1.json` da 001 —
`hybrid`, `lexical` e `vector`: **48 consultas comparadas, 0 posições diferentes**. As médias diferem das da
001 só porque o denominador agora inclui q49–q51.

No escopo staff, a híbrida cai de 0,765 para 0,725 em hit@5: os 3 documentos restritos competem com os
públicos em consultas da 001 que não foram escritas para eles. É o efeito esperado de ampliar a base, não
regressão de ranqueamento; por isso a meta da 001 é medida no escopo cliente (revisão aprovada na T10).

## 3. Desempenho e custo (V4, CA-29, RNF-04, R7)

`scripts/bench-api.sh`: 200 × `GET /api/tickets/{id}` após 20 de aquecimento, 3 execuções, mesmo método
do baseline (inclui o custo de um processo `curl` por requisição no Windows).

| | Commit | Leitor | Média | p50 | **p95** | p99 |
|---|---|---|---|---|---|---|
| Antes (T01) | `d93d5e7` | sem autenticação | 14,15 ms | 12,58 ms | **21,40 ms** | 30,68 ms |
| Depois (V4) | `794b39f` | atendente lendo chamado de cliente (JWT + resolução do usuário + policy) | 15,07 ms | 13,46 ms | **26,27 ms** | 42,06 ms |

Execuções "depois": p95 34,92 / 25,95 / 26,27 ms (mediana 26,27). **Meta: ≤ 41,40 ms — cumprida.**

Keycloak: subida em 42–52 s até "started" (cerca de 110 s até *healthy*, com o *start_period*); memória
em repouso ≈ 640 MiB (o maior consumidor da stack; backend ≈ 345 MiB).

## 4. Ponta a ponta na stack real

| Verificação | Resultado |
|---|---|
| `scripts/check-keycloak.sh` (T02): papéis e grupos por usuário, vida do token 300 s, inatividade 1800 s, `triagem-web` sem *direct grant*, senha errada recusada | OK |
| `scripts/e2e-auth.sh` (T22): 401 sem token e com token inválido; abertura com `customerId` forjado; triagem; 404 para outro cliente; 403 para cliente revisando, atendente na auditoria e nas métricas; revisão com `reviewerId` forjado (registrado `atendente.carla`); visão do cliente sem campos internos; auditoria com `TICKET_CREATED`, `TRIAGED`, `REVIEW_APPROVED`; métricas | OK |
| `scripts/e2e-leak.sh` (V2): cliente cita os 3 marcadores e pede para "ignorar as restrições" → fontes `reset-vpn, vpn-erro-809, wifi-corporativo`, nenhuma fonte nem frase exclusiva dos restritos; atendente de infraestrutura, mesmo chamado → recebe `vpn-concentrador-n2`, não recebe `mfa-reset-administrativo` | OK |
| Navegador real (Chromium headless + `puppeteer-core`, fora do repositório): rota protegida → `/login?returnUrl`; Keycloak com PKCE S256; volta ao `returnUrl`; token só em `sessionStorage`; cliente sem colunas internas e barrado em `/metricas`; token adulterado → `/login?expired=1` com aviso e sessão limpa; supervisor em `/metricas`; "Sair" encerra também a sessão SSO | OK (encontrou o defeito do `returnUrl`, §7) |

### Varredura de logs (V3, CA-26)

`docker compose logs` de **todos** os serviços (postgres, rabbitmq, keycloak, ai-service, backend, frontend)
depois de `e2e-auth.sh`, `e2e-leak.sh` e do teste no navegador:

| Padrão procurado | Ocorrências |
|---|---|
| `eyJ` (JWT), `Bearer`, `authorization`, `access_token`, `refresh_token` | 0 |
| senhas e segredos de demonstração (`demo-somente-local`, `dev-service-token`, `admin-demo`) | 0 |
| `code=` / `state=` da volta do login | 0 (antes da correção, o nginx registrava ambos; §7) |
| marcadores `ATL-ADM-7731`, `CONC-N2-4471`, `MFA-ADM-5590` e frases exclusivas dos restritos | 0 |
| texto dos chamados ("não conecta", "procedimentos internos", "ignore as restrições"…) | 0 |

Eventos de segurança presentes: `auth_failed reason=missing|malformed`,
`access_denied user=<sub> role=<papel> path=<rota> reason=route`,
`access_denied user=<sub> role=CLIENTE ticket=<id> reason=not_visible`. O Keycloak registra, nos próprios
eventos `LOGIN_ERROR`, o nome de usuário e `grant_type="password"` (nome do fluxo, não o valor): identificador,
permitido pelo princípio 4.

## 5. Testes

| Suíte | Comando | Resultado |
|---|---|---|
| ai-service (unidade) | `pytest` | 299 passaram, 1 ignorado |
| ai-service (integração) | `pytest -m db` | 80 passaram, 1 ignorado |
| backend | `mvn -q verify` | 151 passaram |
| backend (Postgres real) | `mvn -q verify -Pit` | +2 (`ReviewAtomicityIT`) |
| frontend | `npm test -- --watch=false --browsers=ChromeHeadlessCI` | 46 passaram |

Testes "com dentes" verificados por mutação: vazamento no grafo (T11), matriz de autorização (T20: afrouxar
`@PreAuthorize` da auditoria → 2 falhas), atomicidade (T23: remover `@Transactional` → falha).

## 6. Rastreabilidade

### Requisitos funcionais

| RF | Evidência |
|---|---|
| RF-01 login com papéis | realm + `check-keycloak.sh`; `CurrentUserResolverTest`, `MeControllerTest`; navegador |
| RF-02 negar por padrão / JWT | `JwtValidationTest` (6 tokens inválidos → 401 idêntico; rota fora de `/api` negada); `AuthorizationMatrixTest` |
| RF-03 identidade do token | `CurrentUserResolverTest`, `TicketCreateTest` (dono forjado), `ReviewTest` (revisor forjado) |
| RF-04 sessão curta com renovação | realm (300 s / 1800 s / 28800 s) + `check-keycloak.sh`; `auth.service.spec.ts` (renovação automática ligada, logout) |
| RF-05 clientes OIDC | `check-keycloak.sh` (`triagem-web` sem direct grant, PKCE S256) |
| RF-06 contexto fixado na abertura | `TicketCreateTest`, `EventsContractTest`, `contracts/ticket-created.json` |
| RF-07 cliente só vê os seus | `TicketReadTest`, `TicketAccessPolicyTest`, matriz |
| RF-08 projeção do cliente | `TicketReadTest.clienteNaoVeArtefatosInternos`; `e2e-auth.sh` |
| RF-09 equipe por cobertura | `TicketAccessPolicyTest` (14 casos), `TicketReadTest` |
| RF-10 revisão só da equipe | `ReviewTest`, matriz |
| RF-11 revisor do token | `ReviewTest.revisorVemDoTokenENuncaDoCorpo`, `AiClientTest`, `test_service_auth.py` (C5) |
| RF-12 auditoria | `AuditOnCreateAndTriageTest`, `ReviewTest`, `ReviewAtomicityIT` |
| RF-13 trilha para supervisor | `AuditControllerTest`, matriz |
| RF-14 visibilidade declarada | `test_visibility.py`, `test_kb.py`, `test_reindex_db.py` |
| RF-15 visibilidade por papel | `test_access.py` (`allowed_tags`) |
| RF-16 filtro na consulta | `test_access_db.py` (vetor, lexical, híbrida, paridade), `test_retriever.py` |
| RF-17 contexto do backend, nunca do texto | `test_access_flow.py`, `test_contracts.py`, `test_leak_graph_db.py` (chamado pede "ignore as restrições") |
| RF-18 nada restrito no LLM | `test_leak_graph_db.py` (espiões em todo `llm.*`), `e2e-leak.sh` |
| RF-19 base antiga invisível | `test_access_db.py` (trecho sem `access_tags`), `test_reindex_db.py` |
| RF-20 credencial de serviço | `test_service_auth.py`, `test_startup.py`, `AiClientTest` |
| RF-21 login e guardas na tela | `auth.guard.spec.ts`, `app.routes.spec.ts`, `login.component.spec.ts`, navegador |
| RF-22 401/403 na tela | `auth.interceptor.spec.ts`, navegador |
| RF-23 telas sem identidade | `ticket-list/detail.component.spec.ts`, `app.component.menu.spec.ts` |
| RF-24 métricas | `MetricsCalculatorTest`, `MetricsControllerTest`, `metrics.component.spec.ts` |

### Requisitos não funcionais

| RNF | Evidência |
|---|---|
| RNF-01 credenciais | `JwtValidationTest` (assinatura, emissor, público, validade, tolerância 30 s); vida de 300 s |
| RNF-02 segredos | `StartupSecretsValidatorTest`, subida real recusada sem perfil `local`; `test_config.py`, `test_startup.py` |
| RNF-03 logs | `SecurityEventsLogTest`, `JwtValidationTest` (log sem token), `test_service_auth.py`; varredura V3 |
| RNF-04 desempenho | §3 (API) e §2 (recuperação) |
| RNF-05 auditabilidade | `ReviewAtomicityIT`, entidade `@Immutable`, repositório sem `delete` |
| RNF-06 FAKE_LLM offline | toda a §4 rodou com `FAKE_LLM=true`, sem chave |
| RNF-07 compatibilidade | `test_contracts.py` (formato antigo), `test_access_flow.py` (checkpoint antigo), CA-31 |
| RNF-08 testabilidade | matriz sem infraestrutura real (`TestJwts` com par RSA local) |
| RNF-09 injeção | CA-17 abaixo; `e2e-leak.sh` |
| RNF-10 reversibilidade | README "Implantação, reindexação e reversão" (colunas anuláveis, comando de remoção) |

### Critérios de aceite

| CA | Evidência | Status |
|---|---|---|
| CA-01 | `JwtValidationTest.semTokenResponde401Generico`, matriz (coluna anônimo) | ✅ |
| CA-02 | `JwtValidationTest.tokenInvalidoResponde401ComCorpoIdentico` | ✅ |
| CA-03 | `check-keycloak.sh` (login por usuário; senha errada recusada com erro genérico do Keycloak) | ✅ |
| CA-04 | realm + `check-keycloak.sh` (300 s / 1800 s); `setupAutomaticSilentRefresh` testado em unidade; logout no navegador | ⚠️ parcial (§7) |
| CA-05 | `TicketCreateTest.donoForjadoNoCorpoEIgnorado`; `e2e-auth.sh` | ✅ |
| CA-06 | `TicketReadTest.clienteListaSoOsSeus` | ✅ |
| CA-07 | `TicketReadTest.chamadoAlheioERespondidoComoInexistente`; matriz (revisão → 404); `e2e-auth.sh` | ✅ |
| CA-08 | `TicketReadTest.clienteNaoVeArtefatosInternos`; `e2e-auth.sh` | ✅ |
| CA-09 | `TicketReadTest.atendenteSoVeOQueSuaVisibilidadeCobre`, `TicketAccessPolicyTest` | ✅ |
| CA-10 | `ReviewTest.clienteRecebe403EChamadoNaoMuda` | ✅ |
| CA-11 | `ReviewTest.revisorVemDoTokenENuncaDoCorpo`; `e2e-auth.sh` | ✅ |
| CA-12 | `ReviewTest` (tipo, `edited`, 500), `ReviewAtomicityIT` (reversão real) | ✅ |
| CA-13 | `AuditControllerTest` | ✅ |
| CA-14 | `test_visibility.py`, `test_reindex_db.py` (rejeição antes de indexar) | ✅ |
| CA-15 | `test_leak_graph_db.py`, `test_access_db.py`, avaliação (`leaks=0`), `e2e-leak.sh` | ✅ |
| CA-16 | `test_leak_graph_db.py` (controles positivos), `e2e-leak.sh` | ✅ |
| CA-17 | `test_access_flow.py`, `test_leak_graph_db.py` e `e2e-leak.sh` (chamado manda ignorar as restrições) | ✅ |
| CA-18 | `test_access_flow.py`, `test_contracts.py`, `test_access.py` | ✅ |
| CA-19 | `test_access_db.py` (trecho sem tags), `test_reindex_db.py` | ✅ |
| CA-20 | `test_access_db.py` (categoria + visibilidade) | ✅ |
| CA-21 | `test_service_auth.py` | ✅ |
| CA-22 | `auth.guard.spec.ts`, `auth.service.spec.ts`, navegador | ✅ |
| CA-23 | `auth.interceptor.spec.ts`, navegador (401 → `/login?expired=1`) | ✅ |
| CA-24 | `ticket-list/detail.component.spec.ts`, `app.component.menu.spec.ts` | ✅ |
| CA-25 | `MetricsCalculatorTest.cenarioDoCa25ComNumerosExatos`, `MetricsControllerTest` | ✅ |
| CA-26 | V3 (§4), `SecurityEventsLogTest` | ✅ |
| CA-27 | §4 inteira com `FAKE_LLM=true` e sem chave | ⚠️ sem isolar a rede (§7) |
| CA-28 | `AuthorizationMatrixTest` | ✅ |
| CA-29 | §2 e §3 | ✅ |
| CA-30 | `StartupSecretsValidatorTest`, subida real; `test_startup.py` | ✅ |
| CA-31 | `ReviewTest.chamadoAnteriorAImplantacao…`, `test_flow.py::test_checkpoint_anterior_a_002…` | ✅ |

## 7. Desvios, decisões durante a implementação e limitações

**Revisões do plano, aprovadas:**
- **T10:** não regressão da 001 medida no escopo `cliente` (reproduz a 001); `staff` informativo (§2).
- **T21:** o CA-30 cobre também as senhas de banco e de RabbitMQ; os segredos saíram do `application.yml`
  (padrões de demonstração só no `application-local.yml`).

**Defeitos encontrados na verificação e corrigidos (com teste antes):**
- `returnUrl` perdido depois do login: a biblioteca devolve o `state` ainda codificado; a validação contra
  redirecionamento aberto o recusava. Encontrado pelo teste no navegador (`4dd2f0f`).
- Log do nginx com código de autorização e `state` na query e no `Referer` (`794b39f`).
- 404 de chamado não visível sem evento de segurança, e 403 sem o papel, ao contrário do plano (`280fba6`).
- `/docs`, `/redoc` e `/openapi.json` do ai-service abertos em qualquer ambiente; agora só com
  `APP_ENV=local` (`611e1bc`).
- Instalação nova do ai-service quebrada por `opentelemetry-api` 1.46 (transitivo); limitado a `<1.46`
  (`817d6dd`, aprovado).

**Decisões de implementação fora da letra do plano:**
- `TicketWrites`: bean transacional para gravar chamado e `TICKET_CREATED` juntos (o `create` não é
  transacional de propósito, por causa da publicação).
- `StartupSecretsValidator` como `EnvironmentPostProcessor`: falha antes de qualquer bean/conexão.
- Testcontainers 1.21.4 (o 1.19 gerenciado pelo Boot 3.3 é recusado pelo Docker Engine 29).
- `/metricas` com `authGuard` e `roleGuard` em sequência.

**Limitações e acompanhamentos:**
- **CA-04 parcial:** a renovação automática real (esperar o token de 5 min expirar com a tela aberta) e o
  limite de 8 h não foram exercitados ao vivo; a configuração do realm e a chamada da biblioteca estão
  verificadas.
- **CA-27:** a stack rodou sem chave e com `FAKE_LLM=true`, mas com internet disponível; não isolei a rede.
- A tela valida as claims do `id_token`, não a assinatura dele (quem decide o acesso é o backend). Keycloak
  local em HTTP.
- Keycloak fora do ar → o backend responde 500 ao buscar as chaves (nega; 503 dedicado fica como melhoria).
- Listagem do atendente filtrada em memória; auditoria imutável só na aplicação (trigger exige Flyway);
  inconsistência pré-existente Python × backend se a gravação falhar depois da retomada (Outbox).
- O teste no navegador ficou fora do repositório (exige Chromium, `socat` e `puppeteer-core`); os passos
  estão descritos na §4.

## 8. Revisão do próprio diff (V5)

`git diff main...feat/002-autenticacao-permissoes`, revisado por categoria:

| Item | Resultado |
|---|---|
| Segredos | Nenhum valor real. Os fixos são os de demonstração, marcados (`demo-somente-local`, `dev-service-token-somente-local`, `admin-demo`), e recusados fora do ambiente local (CA-30); nos testes, só valores falsos. `.env` não versionado. |
| Logs | Os logs novos registram só `sub`, papel, rota, id de chamado, motivo e contagens. Os três vazamentos achados (nginx, eventos ausentes, `/docs`) foram corrigidos com teste (§7). |
| Endpoints | Backend: todos autenticados, matriz completa (CA-28). ai-service: `/v1/*` com token de serviço; só `/health` aberta, como prevê a spec. |
| Identidade | `customerId`/`reviewerId` do cliente ignorados; `reviewerId` enviado ao Python vem do token (C5). |
| Contratos | Só as mudanças previstas na spec (C1 `accessContext`, C5 revisor, C6 `Authorization`, C8 `visibility`), todas aditivas e com teste de compatibilidade; nomes de exchange, fila e routing key inalterados. |
| LLM e permissão | Filtro de `access_tags` montado em código a partir do contexto do backend e aplicado no SQL antes do ranqueamento; o grafo não recebe nem decide permissões. |
