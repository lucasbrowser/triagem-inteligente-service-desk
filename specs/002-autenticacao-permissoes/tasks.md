# Tarefas — 002 Autenticação, autorização e busca com permissão

Referências: [spec.md](spec.md) · [plan.md](plan.md)

**Regras:**
- Uma tarefa por commit (Conventional Commits, citando os RFs).
- TDD: escrever o teste, vê-lo **falhar**, implementar, vê-lo passar.
- Antes de cada commit, rodar a suíte do módulo afetado:
  - ai-service: `pytest`, e também `pytest -m db` quando a tarefa tocar o banco;
  - backend: `mvn -q verify`;
  - frontend: `ng test` (headless) e `ng build`.
- Marcar o checkbox no mesmo commit.
- **[P]** indica tarefa paralelizável com as outras [P] do **mesmo bloco**, depois das dependências.
  Os blocos B (Python), C (Java) e D (Angular) também podem andar em paralelo entre si depois do bloco A,
  exceto onde uma dependência está indicada.
- Se a spec ou o plano se mostrarem errados: **parar** e propor a correção antes de seguir.
- Nada de segredo real em commit. Só os valores de demonstração marcados (plano §2.11).

---

## Bloco A — Fundação

- [x] **T01 — chore(bench): baseline de latência da API antes da segurança**
  - Atende: RNF-04, CA-29 (plano §7, "Desempenho").
  - Teste primeiro: não se aplica (é medição). O script `scripts/bench-api.sh` mede o p95 de
    `GET /api/tickets/{id}` com 200 requisições e aceita um cabeçalho `Authorization` opcional.
  - Feito quando: o script existe, foi executado contra a stack **atual** (sem segurança) e o número
    ficou registrado em `results.md` (rascunho, seção "Baseline").

- [x] **T02 — chore(infra): Keycloak no compose com o realm `triagem`**
  - Atende: RF-01, RF-04, RF-05 (plano §2.1, §5).
  - Teste primeiro: `scripts/check-keycloak.sh`, que deve falhar antes da mudança. Ele obtém um token
    pelo `triagem-cli` para cada usuário de demonstração e confere `iss`, `aud` (`triagem-api`), o papel
    único e os `groups` esperados. Também confere que `triagem-web` **não** aceita direct grant.
  - Feito quando:
    - existem `keycloak/realm-triagem.json` e o serviço `keycloak` no compose (porta 8180,
      *healthcheck*, `KC_HOSTNAME`, admin via `.env`);
    - o `.env.example` ganhou `KEYCLOAK_ADMIN_PASSWORD`;
    - o script passa;
    - os tempos de vida do token e da sessão estão como no plano §2.1.

## Bloco B — ai-service

- [x] **T03 — feat(auth): política de tags de acesso (RF-15, RF-17)** [P]
  - Teste primeiro: `tests/test_access.py`. Tabela com:
    - contexto ausente, `{}`, tipo errado e papel desconhecido → `["public"]`;
    - CLIENTE → `["public"]`, mesmo com equipes;
    - ATENDENTE e SUPERVISOR → público + interno + `team:<t>`;
    - equipes inválidas (maiúsculas, espaço, `team:x`, `*`, 41 caracteres, texto de injeção) descartadas;
    - saída ordenada e sem duplicatas.
  - Feito quando: `app/auth/access.py::allowed_tags` é pura e cobre a tabela (CA-17, CA-18 na parte
    da política).

- [x] **T04 — feat(rag): visibilidade declarada e validada na ingestão (RF-14)** [P]
  - Teste primeiro: `tests/test_visibility.py`:
    - *front matter* válido (os três níveis, várias equipes);
    - inválido (ausente, nível desconhecido, EQUIPE sem equipe, equipe inválida) → `ValueError`;
    - `access_tags` correto por nível;
    - `ingest_document` grava `visibility`, `teams` e `access_tags` nos metadados (com o store simulado);
    - `POST /v1/kb/ingest` com documento inválido → 422 (CA-14).
  - Feito quando: `app/rag/visibility.py` existe; `ingest.py` lê o *front matter* e remove esse bloco
    do conteúdo indexado; `KbDocument` tem `visibility` e `teams` (C6).

- [x] **T05 — feat(kb): níveis na base de exemplo e documentos restritos (Q3)**
  - Depende de: T04.
  - Teste primeiro: `tests/test_kb.py` passa a exigir:
    - *front matter* válido em todos os documentos;
    - de 15 a 25 documentos;
    - os 3 documentos novos com os níveis e as equipes do plano §3;
    - cada marcador (`ATL-ADM-7731`, `CONC-N2-4471`, `MFA-ADM-5590`) aparece **só** no seu documento;
    - nenhum documento contém PII.
  - Feito quando: os 19 documentos são `PUBLICO` e os 3 novos existem.

- [x] **T06 — feat(rag): filtro de acesso na consulta, nos dois ramos (RF-16, RF-19, RNF-03)**
  - Depende de: T03, T04.
  - Teste primeiro:
    - `tests/test_retriever.py`:
      - `access_tags` obrigatório (ausente ou vazio → erro);
      - filtro vetorial = `$and` de igualdades + `$or` de tags;
      - lexical recebe `access_tags`;
      - modo `vector` também filtra;
      - a linha de log tem `scope=` e `access_tags=<n>`, sem nomes nem texto.
    - `tests/integration/test_access_db.py` (`db`):
      - para cada escopo × modo, os documentos devolvidos ⊆ permitidos;
      - paridade entre os ramos vetorial e lexical;
      - trecho sem `access_tags` invisível;
      - categoria + acesso combinados (CA-15 a CA-16 na recuperação, CA-19, CA-20).
  - Feito quando: as duas suítes passam; a avaliação (`run_retrieval_eval`) chama `search` com
    `access_tags` explícito, mesmo que só passe a ter `--scope` na T10.

- [x] **T07 — feat(graph): contexto de acesso do evento até a busca (RF-17, C1)**
  - Depende de: T03, T06.
  - Teste primeiro:
    - `tests/test_contracts.py` lê `contracts/ticket-created.json` (arquivo novo, com `accessContext`)
      e o formato antigo, sem o campo;
    - `tests/test_flow.py`:
      - evento sem contexto, com contexto inválido ou com texto de injeção → `access_tags == ["public"]`
        no estado;
      - `retrieve` repassa as tags em **todas** as tentativas, inclusive depois da reescrita;
      - nenhum nó devolve `access_tags`;
      - estado antigo sem tags → `["public"]`.
  - Feito quando: `TicketCreated.access_context: dict | None`; o worker põe `access_tags` no estado
    inicial; o C7 (`ticket.triaged`) segue inalterado, com o teste de contrato da 001 verde.

- [x] **T08 — feat(config): perfil de ambiente e segredo de serviço com subida segura (RNF-02)** [P]
  - Teste primeiro: `tests/test_config.py` e `tests/test_startup.py`:
    - padrão `APP_ENV=production`;
    - em `production`, `SERVICE_TOKEN` vazio ou `dev-…` → a subida falha com mensagem que **não**
      contém o valor;
    - em `local`, o token de demonstração é aceito (CA-30).
    - os testes existentes ajustam `APP_ENV=local` por fixture.
  - Feito quando: `config.py` tem `app_env` e `service_token`; o `lifespan` valida; o `.env.example`
    documenta.

- [x] **T09 — feat(api): credencial de serviço nos endpoints internos (RF-20, C5, C6)**
  - Depende de: T08.
  - Teste primeiro: `tests/test_service_auth.py`:
    - `/v1/tickets/{id}/review` e `/v1/kb/ingest` sem cabeçalho, com token errado ou com o serviço sem
      token configurado → 401 genérico, e o grafo não é retomado e nada é ingerido (espiões);
    - token correto → fluxo normal;
    - `/health` aberto;
    - `reviewerId` ausente → 422;
    - o log não contém o token (CA-21).
    - `contracts/review-call.json` é validado aqui.
  - Feito quando: a dependência `require_service_token` usa `hmac.compare_digest`, e
    `ReviewRequest.reviewer_id` é obrigatório.

- [x] **T10 — feat(evals): escopo de acesso e contagem de vazamentos na avaliação (CA-29, R9)** [P]
  - Depende de: T05, T06.
  - Teste primeiro: `tests/test_run_retrieval_eval.py`:
    - `--scope staff` é o padrão;
    - `--scope cliente` gera o campo `leaks`, que deve ser 0 com o retriever simulado, e o JSON ganha
      `scope` e `leaks`;
    - `retrieval_dataset.jsonl` ganha consultas para os 3 documentos restritos.
  - Feito quando:
    - os testes passam;
    - a avaliação é determinística;
    - `leaks = 0` nos dois escopos;
    - no escopo **`cliente`**, as 48 consultas originais têm posições idênticas às da
      `fake-run1.json` da 001 nos três modos (critério revisado na Fase 4, aprovado; plano §7).

- [x] **T11 — test(rag): vazamento ponta a ponta no grafo (CA-15, CA-16, RF-18)**
  - Depende de: T05, T07.
  - Teste primeiro (é a própria tarefa): `tests/integration/test_leak_graph_db.py` (`db`):
    - grafo completo em `FAKE_LLM`, com coleção isolada contendo os documentos marcados;
    - chamado de **cliente** que cita os 3 marcadores;
    - espiões em `llm.grade`, `llm.draft` e `llm.verify`;
    - os marcadores não aparecem em `docs`, `sources`, `draft`, `final_reply` nem em nenhum argumento
      enviado ao modelo;
    - controle positivo: o mesmo chamado aberto por atendente de `infraestrutura` recupera
      `CONC-N2-4471`, mas não `MFA-ADM-5590`.
  - Feito quando: o teste passa. Se falhar por defeito do código, a correção entra nesta tarefa.

## Bloco C — backend

- [x] **T12 — feat(security): resource server com negar por padrão e validação de JWT (RF-02, RNF-01)**
  - Teste primeiro: `JwtValidationTest` e `SecurityDefaultsTest`:
    - decoder real com os validadores do plano §2.3, sobre um par RSA gerado no teste;
    - token expirado, com assinatura adulterada, `iss` errado ou `aud` errado, e requisição sem token
      → 401 com corpo idêntico;
    - token válido → passa;
    - rota fora de `/api/**` → negada;
    - `logging.level.org.springframework.security` não é `DEBUG` (CA-01, CA-02, PR3).
  - Feito quando:
    - o `pom.xml` tem security, oauth2-resource-server e spring-security-test;
    - existem `SecurityConfig`, `JwtConfig` e `RestAuthHandlers`;
    - eventos `auth_failed` com motivo e sem token vão para `triagem.security`;
    - o `application.yml` tem `triagem.security.*`;
    - `mvn -q verify` roda testes pela primeira vez neste projeto.

- [x] **T13 — feat(security): identidade derivada do token e `/api/me` (RF-01, RF-03)**
  - Depende de: T12.
  - Teste primeiro: `CurrentUserResolverTest` e `MeControllerTest`:
    - `sub`, `preferred_username`, papel único e equipes reconhecidas;
    - nenhum papel, ou dois papéis → 403 e evento `access_denied reason=role`;
    - grupo desconhecido é ignorado;
    - `/api/me` devolve `{id, username, role, teams}`.
  - Feito quando: `CurrentUser`, `Role`, `CurrentUserResolver` e `MeController` existem.

- [x] **T14 — feat(ticket): solicitante e contexto de acesso na abertura (RF-06, C1, C2)**
  - Depende de: T13.
  - Teste primeiro:
    - `TicketServiceCreateTest`: com `customerId` forjado no corpo, o solicitante é o do token
      (CA-05); o chamado grava `requester*` e `accessTeams` (vazio para cliente); o evento publicado
      tem `customerId = sub` e `accessContext {role, teams}`.
    - `EventsContractTest`: a serialização casa com as chaves de `contracts/ticket-created.json`.
  - Feito quando: `Ticket` tem as colunas novas (anuláveis); `CreateTicketRequest` não tem
    `customerId`; o arquivo `contracts/ticket-created.json` é o mesmo usado pelo Python na T07.

- [x] **T15 — feat(ticket): política de visibilidade, 404 e projeção por papel (RF-07, RF-08, RF-09, D1, D4)**
  - Depende de: T14.
  - Teste primeiro:
    - `TicketAccessPolicyTest` (unitário puro): tabela do plano §2.4, incluindo legado sem
      solicitante e atendente com equipes parciais;
    - `TicketReadTest` (`@WebMvcTest`):
      - cliente lista só os seus (CA-06);
      - chamado alheio → 404 com corpo **idêntico** ao inexistente (CA-07);
      - cliente não recebe `suggestedReply`, `sources`, `confidence` nem `reviewerId`, e só recebe
        `finalReply` quando `RESOLVED` (CA-08);
      - atendente de outra equipe → fora da lista e 404 (CA-09).
  - Feito quando: `TicketAccessPolicy.canView` é a única regra usada por GET e pela listagem, e
    `CustomerTicketResponse` existe.

- [x] **T16 — feat(audit): registro de abertura e triagem (RF-12)** [P]
  - Depende de: T14.
  - Teste primeiro: `AuditOnCreateAndTriageTest`:
    - `create` grava `TICKET_CREATED` com o ator do token;
    - `applyTriage` grava `TRIAGED`, e também `ESCALATED_AUTO` quando escalonado, com ator `system`;
    - `AuditEventRepository` não expõe `delete` (verificado por reflexão).
  - Feito quando: `AuditEvent` (`@Immutable`), `AuditEventType` e `AuditEventRepository` existem.

- [x] **T17 — feat(review): revisão por papel, revisor do token e gravação atômica (RF-10, RF-11, RF-12, C4, C5)**
  - Depende de: T15, T16.
  - Teste primeiro: `ReviewTest`:
    - cliente → 403 e o chamado não muda (CA-10);
    - atendente "ana" com `reviewerId: "carlos"` no corpo → `AiClient` recebe `reviewerId=<sub da ana>`,
      o chamado grava `reviewerId` e `reviewerUsername` da ana, e a auditoria tem `REVIEW_*` com a ana
      (CA-11);
    - `edited` calculado como no plano §2.8;
    - `AiClient` envia `Authorization: Bearer <ai.service-token>` (MockRestServiceServer) com o corpo
      de `contracts/review-call.json`;
    - se `AuditEventRepository.save` falhar, `ReviewCommitter` propaga a exceção e a resposta é 500.
      A reversão no banco é coberta pela T23.
  - Feito quando: `ReviewRequest` não tem `reviewerId`; `ReviewCommitter` é `@Transactional` e separado
    do serviço; o 409 e o 502 atuais se mantêm.

- [x] **T18 — feat(audit): trilha do chamado para o supervisor (RF-13)** [P]
  - Depende de: T16, T15.
  - Teste primeiro: `AuditControllerTest`:
    - supervisor recebe a trilha em ordem cronológica;
    - atendente e cliente → 403;
    - chamado inexistente → 404 (CA-13).
  - Feito quando: `GET /api/tickets/{id}/audit` existe.

- [x] **T19 — feat(metrics): métricas do supervisor (RF-24, Q4)** [P]
  - Depende de: T16.
  - Teste primeiro:
    - `MetricsCalculatorTest`: cenário do CA-25 (6 aprovados, 2 editados, 2 rejeitados, 3 escalonados
      automaticamente) com os números exatos, mais edição sem mudança contando como aprovação, divisão
      por zero → `null` e limites do período;
    - `MetricsControllerTest`: padrão de 7 dias; `to < from` ou mais de 366 dias → 400; atendente e
      cliente → 403.
  - Feito quando: `MetricsCalculator` (puro) e `MetricsController` existem.

- [x] **T20 — test(backend): matriz de autorização completa (RNF-08, CA-28)**
  - Depende de: T13 a T19.
  - Teste primeiro (é a própria tarefa): `AuthorizationMatrixTest`, parametrizado com todos os
    endpoints × {anônimo, cliente dono, cliente não dono, atendente cobrindo, atendente não cobrindo,
    supervisor, sem papel, dois papéis} → status esperado, sem Postgres, RabbitMQ ou Keycloak.
  - Feito quando: a matriz passa, e qualquer endpoint novo sem linha na matriz faz o teste falhar. A
    lista de endpoints vem do `RequestMappingHandlerMapping`.

- [x] **T21 — feat(config): segredos por ambiente e subida segura no backend (RNF-02, CA-30)** [P]
  - Depende de: T17.
  - Teste primeiro: `StartupSecretsValidatorTest`:
    - fora do perfil `local`, `ai.service-token` vazio ou `dev-…` → falha com mensagem sem o valor;
    - fora do perfil `local`, senha do banco vazia ou `triagem` e senha do RabbitMQ vazia ou `guest`
      → falha citando só o nome da variável (revisão aprovada: plano §2.11);
    - no perfil `local`, os valores de demonstração são aceitos;
    - com segredos reais, sobe fora do `local`.
  - Feito quando:
    - o validador existe;
    - existe `application-local.yml` com os valores de demonstração, marcados;
    - o `application.yml` não tem padrão para senha do banco, senha do RabbitMQ nem token de serviço;
    - a chave do token é `${AI_SERVICE_TOKEN:}`, como no plano §5.

- [x] **T22 — chore(compose): backend e IA com perfis, segredo de serviço e Keycloak**
  - Depende de: T02, T09, T21.
  - Teste primeiro: `scripts/e2e-auth.sh` (falha antes): com a stack de pé, faz login pelo
    `triagem-cli`, cria um chamado como cliente, espera `AWAITING_REVIEW`, revisa como atendente e lê
    como cliente. Também confere que uma requisição sem token dá 401.
  - Feito quando:
    - o compose passa `APP_ENV=local`, `SPRING_PROFILES_ACTIVE=local`, `SERVICE_TOKEN`/`AI_SERVICE_TOKEN`
      e `OIDC_*`;
    - o backend tem `depends_on` do Keycloak saudável;
    - o script passa depois de `python -m app.rag.reindex kb`.

- [ ] **T23 — test(backend): atomicidade da revisão com Postgres real (RNF-05, CA-12)**
  - Depende de: T17.
  - Teste primeiro (é a própria tarefa): `ReviewAtomicityIT` (perfil Maven `it`, Testcontainers
    `pgvector/pgvector:pg16`). Uma falha forçada ao salvar a auditoria deixa o chamado em
    `AWAITING_REVIEW` e não grava auditoria.
  - Feito quando: `mvn -q verify -Pit` passa com Docker, e `mvn -q verify` padrão segue sem Docker.

## Bloco D — frontend

- [ ] **T24 — chore(frontend): infraestrutura de testes (Karma, Jasmine e ChromeHeadless em contêiner)**
  - Teste primeiro: `app.component.spec.ts` (renderiza o cabeçalho).
  - Feito quando: `npm test -- --watch=false --browsers=ChromeHeadlessCI` passa no contêiner `node:20`
    com Chromium instalado, e o comando está documentado no CLAUDE.md. Se for inviável, **parar** (PR4).

- [ ] **T25 — feat(auth): login OIDC, sessão e usuário atual (RF-01, RF-04, RF-21)**
  - Depende de: T24.
  - Teste primeiro:
    - `auth.service.spec.ts`: com a `OAuthService` simulada, `login(returnUrl)` inicia o fluxo de código
      com `state=returnUrl`; depois do login navega ao `returnUrl`; `logout()` limpa a sessão e chama o
      *end session*; `me()` vem de `/api/me`;
    - `login.component.spec.ts`: mensagem de sessão expirada com `?expired=1`.
  - Feito quando: existe `angular-oauth2-oidc` 19.x; a sessão usa `sessionStorage` e renovação
    automática; o cabeçalho mostra o usuário e o botão "Sair".

- [ ] **T26 — feat(auth): guardas e interceptador 401/403 (RF-21, RF-22)**
  - Depende de: T25.
  - Teste primeiro:
    - `auth.guard.spec.ts`: sem sessão → `/login?returnUrl=…` (CA-22);
    - `roleGuard` nega quem não é supervisor;
    - `auth.interceptor.spec.ts`:
      - anexa o *bearer* só em `/api/`;
      - 401 → limpa a sessão e vai para `/login?expired=1` (CA-23);
      - 403 → `/sem-permissao`, sem repassar dados.
  - Feito quando: as rotas estão protegidas e o `ForbiddenComponent` existe.

- [ ] **T27 — feat(tickets): telas sem identidade e por papel, histórico para o supervisor (RF-08, RF-13, RF-23)**
  - Depende de: T26.
  - Teste primeiro:
    - `ticket-list.component.spec.ts` e `ticket-detail.component.spec.ts` (`HttpTestingController`):
      - nenhuma requisição carrega `customerId` ou `reviewerId`;
      - o cliente não vê o bloco de revisão nem as fontes;
      - o atendente vê;
      - o supervisor vê "Histórico" (CA-24).
  - Feito quando: `models.ts` e `api.service.ts` estão atualizados, e `reviewerId: 'atendente'` foi
    removido.

- [ ] **T28 — feat(metrics): tela de métricas do supervisor (RF-24)** [P]
  - Depende de: T26.
  - Teste primeiro: `metrics.component.spec.ts`:
    - consulta `/api/metrics` com o período;
    - mostra as taxas em %;
    - `null` vira "—".
  - Feito quando: a rota `/metricas` usa o `roleGuard` e o menu só aparece para o supervisor.

## Bloco E — documentação

- [ ] **T29 — docs: README, CLAUDE.md e .env.example (autenticação, usuários de teste e token local)**
  - Depende de: T22, T27.
  - Teste primeiro: não se aplica. A verificação é executar os comandos documentados numa stack limpa.
  - Feito quando:
    - o README tem a seção "Autenticação" com:
      - os usuários de demonstração;
      - como obter um token com `curl`;
      - a ordem de implantação;
      - a reindexação obrigatória;
      - a reversão e seus efeitos (plano §9);
    - o CLAUDE.md tem o Keycloak na arquitetura e os comandos de teste do backend e do frontend;
    - o `.env.example` está completo.

## Bloco F — Fase 5 (verificação, depois de todas as tarefas acima)

- [ ] **V1** — `results.md`: rastreabilidade RF/RNF/CA → teste ou evidência.
- [ ] **V2** — E2E de vazamento na stack real: um cliente cita os marcadores e nenhum documento
  restrito aparece em fonte, trecho ou resposta sugerida. Um atendente de `infraestrutura` recebe o
  seu documento e não o da equipe `acessos`.
- [ ] **V3** — Logs de todos os serviços depois do E2E: busca por padrões de token (`eyJ`), `Bearer`,
  senhas de demonstração, marcadores e texto dos chamados (CA-26).
- [ ] **V4** — Desempenho: p95 da API antes × depois (T01) e avaliação de recuperação
  `--scope cliente` (não regressão da 001) e `--scope staff` (informativo) (CA-29, R9). Memória e tempo de subida do Keycloak (R7).
- [ ] **V5** — Revisão do próprio diff: segredos, logs com dados sensíveis, endpoints sem proteção,
  quebras de contrato.
- [ ] **V6** — Descrição do PR em arquivo e link de comparação.

## Ordem sugerida

```
A: T01 → T02
B: T03 ∥ T04 ∥ T08 → T05 → T06 → T07 → T09 → T10 ∥ T11
C: T12 → T13 → T14 → T15 → T16 → T17 → T18 ∥ T19 ∥ T21 → T20 → T23
D: T24 → T25 → T26 → T27 ∥ T28
E: T22 (depois de T02, T09, T21) → T29
F: V1…V6
```

Execução prevista: sequencial, na ordem A → B → C → D → E → F, uma tarefa por commit.
