# Plano técnico — 002 Autenticação, autorização e busca com permissão

| Campo | Valor |
|---|---|
| Spec | [spec.md](spec.md) (aprovada v1) |
| Status | **Aprovado (v1)**, com §7 revisto na T10 e §2.11/§5 revistos na T21 (senhas de serviço no CA-30) |
| Tarefas | [tasks.md](tasks.md) |

## 1. Visão geral

```
navegador ──(login OIDC, código + PKCE)──▶ Keycloak (realm "triagem")
    │  Bearer <access token JWT, 5 min>                │ JWKS (chaves públicas)
    ▼                                                  ▼
Angular ──/api──▶ Spring Boot (resource server) ── valida assinatura, iss, aud, exp
                     │  CurrentUser {id, username, role, teams}   ← só do token
                     │  TicketAccessPolicy (dono / equipe / papel; nega por padrão)
                     │  AuditEvent (mesma transação da mudança de status)
                     │
                     ├─ ticket.created {..., customerId = sub, accessContext {role, teams}} ─▶ RabbitMQ ─▶ worker Python
                     │                                                                          │
                     │                                         access.py: contexto → access_tags permitidas
                     │                                         (ausente/inválido → ["public"])
                     │                                                                          ▼
                     │                                         retriever: filtro de access_tags NA CONSULTA,
                     │                                         nos ramos vetorial e lexical, antes da fusão
                     │
                     └─ POST /v1/tickets/{id}/review  (Authorization: Bearer SERVICE_TOKEN; reviewerId do token)
```

**Princípio de construção.** Toda decisão de acesso é código determinístico em dois pontos:
- `TicketAccessPolicy` no Java decide quem vê e quem revisa um chamado;
- `app/auth/access.py` no Python decide quais `access_tags` a busca pode retornar.

Nenhum dos dois lê o texto do chamado, os documentos ou a saída do LLM. O grafo LangGraph recebe as
permissões já resolvidas e não tem como alterá-las.

## 2. Decisões técnicas e alternativas

### 2.1 Provedor de identidade: Keycloak no compose (escolhido) × emissor próprio no Spring

| Critério | **Keycloak 26 (`start-dev --import-realm`)** | Emissor próprio (endpoint de login + JWT assinado no Spring) |
|---|---|---|
| Código de segurança novo | Quase nenhum: login, hash de senha, sessão, refresh, rotação e logout vêm prontos | Hash de senha, emissão e rotação de refresh, revogação, tela de login, proteção contra força bruta: tudo escrito à mão |
| Risco | Configuração (realm, cliente, mapeadores) | Implementação: "não escreva sua própria autenticação" |
| Eventos de falha de login (RNF-03) | Já existem (`eventsEnabled`) | Escritos à mão |
| Custo local | +1 contêiner, ~500–700 MB de RAM, 20–40 s para subir (R7) | Nenhum |
| Testes offline (RNF-06) | Não precisa de Keycloak: os testes usam JWT simulado ou assinado com chave local (§7) | Igual |
| Migração para SSO corporativo (fora de escopo) | Trivial (federação) | Reescrita |

**Escolha: Keycloak.** O custo de RAM e de tempo de subida é aceitável num ambiente de demonstração e
fica medido na Fase 5 (R7). O ganho em segurança é dominante: o sistema não guarda senha e não escreve
lógica de sessão própria.

Configuração do realm `triagem` (arquivo `keycloak/realm-triagem.json`, importado na subida):
- **Clientes:**
  - `triagem-web`: público, Authorization Code + **PKCE S256**, sem direct grant, `redirectUris`
    e `webOrigins` em `http://localhost:4200/*`;
  - `triagem-cli`: público, **só direct grant**, marcado "SÓ PARA DESENVOLVIMENTO LOCAL", usado para
    obter token com `curl` (README) e no E2E.
- **Audiência:** mapeador *audience* `triagem-api` nos dois clientes. O backend exige `aud`
  contendo `triagem-api`.
- **Papéis de realm:** `CLIENTE`, `ATENDENTE` e `SUPERVISOR`.
- **Grupos:** `infraestrutura`, `aplicacoes` e `acessos`. O mapeador *group membership* gera a claim
  `groups` com nomes simples, sem caminho.
- **Tempos:**
  - `accessTokenLifespan` = 300 s;
  - `ssoSessionIdleTimeout` = 1800 s, que é a inatividade do RF-04;
  - `ssoSessionMaxLifespan` = 28800 s, que é o limite máximo do RF-04;
  - `revokeRefreshToken` = true, com rotação.
- **Outros:** `bruteForceProtected` = true, `eventsEnabled` = true, `internationalizationEnabled` com
  `defaultLocale` = `pt-BR`.
- **Usuários de demonstração (RF-05):**

  | Usuário | Papel | Grupos |
  |---|---|---|
  | `cliente.ana` | CLIENTE | — |
  | `cliente.bruno` | CLIENTE | — |
  | `atendente.carla` | ATENDENTE | `infraestrutura` |
  | `atendente.diego` | ATENDENTE | `aplicacoes` |
  | `supervisor.eva` | SUPERVISOR | os 3 grupos |

  A senha de demonstração vem no JSON do realm, marcada como demonstração.
- **Emissor fixo:** `KC_HOSTNAME=http://localhost:8180` faz o `iss` sair sempre como
  `http://localhost:8180/realms/triagem`, quer o token seja pedido pelo navegador, quer pelo `curl`.
  `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true` deixa o backend buscar o JWKS pela rede interna, em
  `http://keycloak:8080/...`.

### 2.2 Formato das claims e identidade no backend

| Claim | Uso |
|---|---|
| `sub` | **id** estável do usuário: dono do chamado e revisor |
| `preferred_username` | nome exibido, gravado como *snapshot* junto do id |
| `realm_access.roles` | papel. Exatamente **um** de CLIENTE, ATENDENTE ou SUPERVISOR. Nenhum ou mais de um → **403** em tudo (negar por padrão), com o evento de segurança registrado. |
| `groups` | equipes. Só os valores presentes em `triagem.security.teams` são aceitos, e os demais são ignorados. |
| `iss`, `aud`, `exp`, `nbf` | validados pelo `JwtDecoder` |

`CurrentUser(id, username, role, Set<String> teams)` é montado **só** a partir do `Jwt` autenticado,
por um `CurrentUserResolver`. Nenhum controller lê identidade do corpo. Os records de requisição
**deixam de ter** `customerId` e `reviewerId`. Se o cliente ainda enviar esses campos, o Jackson os
ignora (`FAIL_ON_UNKNOWN_PROPERTIES=false`, padrão do Spring Boot), o que cumpre a D2 e os CA-05 e
CA-11.

### 2.3 Spring Security (negar por padrão, RF-02)

- `spring-boot-starter-oauth2-resource-server` com `NimbusJwtDecoder.withJwkSetUri(<interno>)`.
- Validadores: `JwtTimestampValidator` (exp e nbf, com 30 s de tolerância), `JwtIssuerValidator`
  (emissor configurado) e um validador de audiência (`triagem-api`).
- `SecurityFilterChain`:
  - stateless e sem sessão HTTP;
  - CSRF desligado, porque a credencial é *bearer* em cabeçalho e não existe cookie de sessão;
  - CORS sem configuração, porque o frontend fala com `/api` pela mesma origem (nginx e proxy do
    `ng serve`);
  - regras, em ordem:

    ```
    /api/**     -> authenticated()   (o papel é decidido nos métodos com @PreAuthorize e na policy)
    anyRequest  -> denyAll()
    ```

    Não há endpoint público no backend. A verificação de saúde fica só no ai-service, que é a exceção
    prevista no RF-20.
- `@EnableMethodSecurity`:
  - revisão: `@PreAuthorize("hasAnyRole('ATENDENTE','SUPERVISOR')")`;
  - métricas e auditoria: `hasRole('SUPERVISOR')`.
- `AuthenticationEntryPoint` (401) e `AccessDeniedHandler` (403) respondem com corpo genérico em pt-BR
  (`{"error":"não autenticado"}` e `{"error":"sem permissão"}`). O motivo vai para o log de segurança
  (RNF-03), sem token.

### 2.4 Política de acesso a chamados (RF-07 a RF-10, D1, Q1)

O chamado guarda o **contexto de acesso** fixado na abertura (D5): `requesterId`, `requesterUsername`,
`requesterRole` e `accessTeams` (equipes do solicitante; vazio para cliente). `TicketAccessPolicy`
decide:

| Papel do leitor | Pode ver o chamado se… |
|---|---|
| CLIENTE | `ticket.requesterId == user.id` |
| ATENDENTE | `ticket.accessTeams ⊆ user.teams`. Um chamado de cliente tem `accessTeams` vazio, então todo atendente o vê. |
| SUPERVISOR | sempre (cobre todas as equipes, Q1) |
| sem papel válido | nunca |

- **Não pode ver → 404** com o mesmo corpo de "chamado não encontrado" (D1). Isso vale para GET,
  revisão e auditoria.
- **Pode ver, mas a ação não é permitida → 403.** Exemplo: cliente revisando o próprio chamado.
- A **listagem** aplica a mesma regra na consulta:
  - CLIENTE: `findByRequesterId`;
  - ATENDENTE: filtro em memória com a mesma função da policy, sobre a lista ordenada. O volume local
    é pequeno, e a paginação fica registrada como acompanhamento;
  - SUPERVISOR: todos.
- A regra fica numa única função pura, `canView(user, ticket)`, para que GET e listagem nunca divirjam.
- **Chamados legados** (`requesterId` nulo): nenhum cliente os vê. Contam como contexto PÚBLICO, sem
  equipes, então qualquer atendente ou supervisor os vê. Isso atende à seção 8 da spec.

**Projeção por papel (RF-08, D4):**
- CLIENTE recebe `CustomerTicketResponse`, com `id`, `subject`, `body`, `channel`, `status`,
  `createdAt`, `updatedAt` e `finalReply`, este só quando `RESOLVED`.
- Equipe recebe `TicketResponse`, como hoje, mas com `customerId` = `requesterUsername` e
  `reviewerId` = `reviewerUsername`.

A projeção é escolhida no controller a partir do papel, e nunca a partir de um parâmetro da requisição.

### 2.5 Contexto de permissão para o Python (RF-15 a RF-17) — como chega e como vira filtro

- **Como chega:** no evento `ticket.created` (C1). O backend inclui
  `accessContext: {"role": "...", "teams": [...]}`, derivado do `CurrentUser` no momento da abertura,
  e `customerId` passa a ser o `sub` do solicitante.
- **Por que no evento:** a busca acontece na triagem, que é assíncrona. Não há usuário presente para
  apresentar token no Python, e o worker não recebe token (R2 da spec: broker confiável).
- **Alternativas descartadas:**
  - repassar o JWT do usuário ao Python: ele expira em 5 min, a fila pode atrasar, e o token
    trafegaria e ficaria parado no broker;
  - o Python consultar o backend: cria uma dependência circular e piora a disponibilidade.

`app/auth/access.py` (função pura, sem I/O):

```python
def allowed_tags(ctx: dict | None) -> list[str]:
    # contexto ausente, malformado, papel desconhecido → ["public"]          (RF-17, D3, princípio 8)
    # CLIENTE                                         → ["public"]
    # ATENDENTE / SUPERVISOR                          → ["public", "internal", "team:<t>" ...]
    #   cada equipe deve casar ^[a-z0-9][a-z0-9_-]{0,39}$; equipes inválidas são descartadas
```

- O campo do evento é tipado como `dict | None` no Pydantic. Assim, um contexto inválido **não**
  invalida a mensagem (o que mandaria o chamado para a DLQ): ele vira `["public"]` (CA-18).
- O worker coloca `access_tags` no **estado inicial do grafo**. O nó `retrieve` lê o valor do estado e
  o repassa para `retriever.search(..., access_tags=...)` em **todas** as tentativas.
- Nenhum nó tem como escrever `access_tags`: só o worker o define, e um teste garante que os nós não
  devolvem essa chave.
- Checkpoints antigos sem `access_tags` só são retomados na revisão, que não faz busca. Mesmo assim,
  `retrieve` trata o valor ausente como `["public"]`.

### 2.6 Esquema de visibilidade na base (RF-14, RF-16, RF-19)

**Declaração no documento.** Cada `.md` passa a ter um *front matter* mínimo, lido por um parser
próprio de `chave: valor`, sem nova dependência:

```
---
visibility: EQUIPE          # PUBLICO | INTERNO | EQUIPE
teams: infraestrutura       # obrigatório só para EQUIPE; separado por vírgula
---
# Título
```

Na API de ingestão (C6), `KbDocument` ganha `visibility` e `teams`. A validação é a mesma nos dois
caminhos (`app/rag/visibility.py`). Valor ausente, desconhecido, ou EQUIPE sem equipe ou com equipe
inválida → `ValueError` na CLI e **422** na API, e nada é indexado (CA-14).

**Metadados de cada trecho.** Mantêm os atuais e ganham três campos:

| Campo | Exemplo | Uso |
|---|---|---|
| `visibility` | `"EQUIPE"` | exibição e diagnóstico |
| `teams` | `["infraestrutura"]` | exibição e diagnóstico |
| `access_tags` | `["team:infraestrutura"]` | **filtro** |

Mapeamento: PUBLICO → `["public"]`, INTERNO → `["internal"]`, EQUIPE → `["team:<t>", ...]`.

**Filtro "casa alguma tag" aplicado na consulta**, nos dois ramos e antes da fusão e da reordenação:
- **ramo vetorial (PGVector):**

  ```
  {"$and": [ <filtros de igualdade atuais>,
             {"$or": [{"access_tags": {"$eq": t}} for t in allowed]} ]}
  ```

  O PGVector traduz `$eq` em `jsonb_path_match(cmetadata, '$.access_tags == $value')`. No modo
  *lax* do jsonpath, a comparação desembrulha o array, então "o array contém `t`" é verdadeiro. **Isso
  foi verificado no Postgres do compose:** `["x","team:y"] == "team:y"` dá `t`, e campo ausente dá `f`.
- **ramo lexical (SQL próprio):** mais um predicado, com parâmetro ligado:

  ```sql
  AND (e.cmetadata -> 'access_tags') ?| CAST(:access_tags AS text[])
  ```
- **trecho sem `access_tags`** (indexado antes da feature): os dois predicados dão falso, então o
  trecho é **invisível** (D3, RF-19, CA-19). Não há caminho de código "sem filtro de acesso". A
  assinatura é `search(query, category=None, k=None, filters=None, *, access_tags)`:
  - `access_tags` é **obrigatório**, e uma lista vazia gera `ValueError`;
  - não há valor padrão que signifique "tudo";
  - os chamadores (nó `retrieve`, avaliação) passam a lista explicitamente.
- **teste de paridade** (integração): para cada combinação de tags, os ramos vetorial e lexical
  devolvem só trechos permitidos, e um conjunto idêntico de documentos elegíveis.

Alternativas descartadas:
- **Campo escalar `visibility` + `$in`:** não representa documento de várias equipes.
- **Chaves booleanas por equipe** (`team_infra: "1"`): espalha nomes dinâmicos de chave no filtro e
  complica a validação.
- **Coleção separada por nível:** multiplica a busca e a fusão, e um documento EQUIPE de várias
  equipes ficaria duplicado.
- **Pós-filtro em Python:** proibido pelo princípio 9 e pela spec.

**Índice:** com 22 documentos, nenhum índice é necessário. Para bases maiores, o acompanhamento é um
índice GIN em `(cmetadata -> 'access_tags')`, medido antes de entrar.

### 2.7 Credencial entre serviços (RF-20)

- **Segredo compartilhado** `SERVICE_TOKEN`, enviado pelo backend como
  `Authorization: Bearer <token>` nas chamadas ao Python.
- No Python, uma dependência FastAPI `require_service_token` compara com `hmac.compare_digest`. Sem
  cabeçalho, ou com valor diferente → 401 genérico. Se o serviço estiver **sem** token configurado, o
  endpoint sempre nega.
- Fica aplicada em `/v1/tickets/{id}/review` e `/v1/kb/ingest`. `/health` fica aberto.
- **Alternativa:** *client credentials* do Keycloak para o backend. Foi descartada por ora: põe o
  Keycloak no caminho da revisão e exige que o Python valide JWT, sem ganho real numa rede interna. Fica
  registrada como evolução natural.
- A porta 8000 continua publicada no compose para depuração local, agora protegida, o que trata o R3.

### 2.8 Auditoria (RF-12, RF-13, RNF-05)

A entidade `AuditEvent` vira a tabela `audit_events`:

| Coluna | Descrição |
|---|---|
| `id` | identificador do registro |
| `ticket_id` | chamado |
| `type` | um de `TICKET_CREATED`, `TRIAGED`, `ESCALATED_AUTO`, `REVIEW_APPROVED`, `REVIEW_EDITED`, `REVIEW_REJECTED` |
| `actor_id` | `sub`, ou `"system"` para eventos da triagem |
| `actor_username` | nome no momento do evento |
| `actor_role` | papel no momento do evento |
| `edited` | se o texto final difere da sugestão |
| `occurred_at` | `Instant.now()` do servidor |

- **Imutável na aplicação:**
  - entidade `@Immutable`, sem setters públicos;
  - repositório estende `Repository<AuditEvent, Long>` e expõe só `save` e as consultas, sem
    `delete` e sem `saveAll` de atualização;
  - nenhum endpoint de escrita.
- O bloqueio no banco por *trigger* fica fora de escopo, porque o projeto ainda não tem migrações
  versionadas (Flyway fora de escopo) e foi registrado como acompanhamento.
- **`edited`:** é `action == edit` **e** `trim(finalReply) != trim(suggestedReply)`. Uma edição sem
  mudança conta como aprovação sem edição (Q4).
- **Atomicidade (RNF-05):**
  - `review()` chama o Python **fora** da transação;
  - em seguida, `ReviewCommitter.commit(...)` (`@Transactional`, outro bean para o proxy funcionar)
    grava o status do chamado **e** o `AuditEvent` juntos. Se um falha, os dois revertem (CA-12).
  - Limitação **pré-existente**, que fica registrada: se o commit no backend falhar **depois** de o
    Python retomar o grafo, o Python fica `RESOLVED` e o backend `AWAITING_REVIEW`. A nova tentativa
    recebe 409. A correção é o padrão Outbox, que já está fora de escopo no README. A spec cobre a
    atomicidade no lado do backend.
- **Triagem:** `applyTriage` grava `TRIAGED` e, se o status for `ESCALATED`, também `ESCALATED_AUTO`,
  na mesma transação.
- **Abertura:** `create` grava `TICKET_CREATED` na mesma transação do `save` (antes da publicação,
  como hoje).
- **Consulta:** `GET /api/tickets/{id}/audit`, só SUPERVISOR. Responde em ordem cronológica, aplica
  antes a regra de visibilidade (404 se não visível) e devolve `type`, `actorUsername`, `actorRole`,
  `edited` e `occurredAt`.

### 2.9 Métricas (RF-24, Q4)

`GET /api/metrics?from=YYYY-MM-DD&to=YYYY-MM-DD`, só SUPERVISOR.
- Padrão: os últimos 7 dias, até hoje, inclusive.
- Datas em UTC, intervalo `[from 00:00, to+1 00:00)`.
- `to < from` ou intervalo maior que 366 dias → 400.

Cálculo em `MetricsCalculator`, função pura sobre a lista de `AuditEvent` do período:

| Campo | Definição |
|---|---|
| `triaged` | # `TRIAGED` |
| `reviewed` | # `REVIEW_*` |
| `approvedAsIs` | # `REVIEW_APPROVED` + # `REVIEW_EDITED` com `edited=false` |
| `edited` | # `REVIEW_EDITED` com `edited=true` |
| `rejected` | # `REVIEW_REJECTED` |
| `escalatedAuto` | # `ESCALATED_AUTO` |
| `escalatedByRejection` | = `rejected` |
| `approvalRate` | `approvedAsIs / reviewed` |
| `editRate` | `edited / reviewed` |
| `rejectionRate` | `rejected / reviewed` |
| `escalationRate` | `(escalatedAuto + rejected) / triaged` |

Divisão por zero → `null` (a tela mostra "—"). A consulta é
`findByOccurredAtGreaterThanEqualAndOccurredAtLessThan`. Para o volume local, agregar em memória basta.
A agregação em SQL fica como acompanhamento.

### 2.10 Frontend (RF-21 a RF-23)

- **Biblioteca:** `angular-oauth2-oidc` (v19, compatível com Angular 19). Faz o fluxo de código com
  PKCE, valida o `id_token` e renova o token pelo refresh token com `setupAutomaticSilentRefresh()`,
  o que cumpre o RF-04.
- **Armazenamento:** `sessionStorage`, que é limpo ao fechar a aba (R4).
- **Configuração** em `src/environments/` (emissor `http://localhost:8180/realms/triagem`, cliente
  `triagem-web`, escopo `openid profile`).
- **`/login` (`LoginComponent`):**
  - botão "Entrar", que leva à tela do Keycloak em pt-BR;
  - mensagem "Sua sessão expirou. Entre novamente." quando `?expired=1`;
  - guarda o `returnUrl` em `state` e volta para ele depois do login (CA-22).
- **Guardas:**
  - `authGuard` em todas as rotas, exceto `/login`;
  - `roleGuard(['SUPERVISOR'])` em `/metricas`.
- **Papel:** vem de `GET /api/me`. A interface obedece ao servidor e não decodifica permissão do token.
- **`authInterceptor`:**
  - anexa o *bearer* **só** a URLs que começam com `/api/`;
  - em **401**, limpa a sessão local e navega para `/login?expired=1&returnUrl=…`;
  - em **403**, navega para `/sem-permissao` (componente simples) e não repassa dado parcial (CA-23).
- **Telas:**
  - lista e criação **sem** campo de cliente;
  - detalhe: o bloco de revisão e as fontes só aparecem para a equipe. Para o cliente, aparecem
    status e resposta final;
  - `/metricas`: tabela com seletor de período;
  - detalhe, só para supervisor: seção "Histórico" com a auditoria;
  - cabeçalho: nome do usuário, papel e botão "Sair" (`logOut()`, que encerra também a sessão no
    Keycloak).
- **Remover** `reviewerId: 'atendente'` e o tipo `customerId` dos modelos de requisição (CA-24).

### 2.11 Segredos e perfis (RNF-02, CA-30)

| Serviço | Perfil | Segredos | Regra de subida |
|---|---|---|---|
| ai-service | `APP_ENV` (padrão **`production`**, porque o padrão seguro é o mais restrito) | `SERVICE_TOKEN` | Em `production`, recusa subir se `SERVICE_TOKEN` estiver vazio ou começar com `dev-`. O erro diz "SERVICE_TOKEN ausente ou de demonstração" e não mostra o valor. |
| backend | `SPRING_PROFILES_ACTIVE` (sem `local` = produção) | `AI_SERVICE_TOKEN` (o mesmo valor), `SPRING_DATASOURCE_PASSWORD`, `SPRING_RABBITMQ_PASSWORD` | Um `StartupSecretsValidator` falha a subida fora do perfil `local` se: o token estiver vazio ou começar com `dev-`; a senha do banco estiver vazia ou for `triagem`; a senha do RabbitMQ estiver vazia ou for `guest`. A mensagem cita só o nome da variável, nunca o valor. O `application.yml` **não tem padrão** para nenhum desses segredos; os valores de demonstração ficam só no `application-local.yml`, marcados como tal. |
| keycloak | — | `KEYCLOAK_ADMIN_PASSWORD` | Lido do `.env`. Senhas dos usuários de demonstração no JSON do realm, marcadas. |

Revisão da T21: o RNF-02 cita "senhas de serviço" e o CA-30, "segredos de demonstração ou sem segredos". A
versão anterior validava só o token e deixava `triagem` como padrão da senha do banco no arquivo base, o
que não cumpria o CA-30. Sem o perfil `local`, `mvn spring-boot:run` passa a exigir os segredos; o
comando local documentado usa `-Dspring-boot.run.profiles=local`.

O compose define `APP_ENV=local`, `SPRING_PROFILES_ACTIVE=local` e
`SERVICE_TOKEN=${SERVICE_TOKEN:-dev-service-token-somente-local}`, usado pelos dois serviços. O
`.env.example` documenta os três. O `.env` continua fora do versionamento.

**Logs (RNF-03):**
- Python: nunca registra cabeçalhos.
- Spring: `logging.level.org.springframework.security=INFO`, nunca `DEBUG`, porque em `DEBUG` ele
  loga o token.
- Os eventos de segurança usam o logger `triagem.security`:
  - `auth_failed reason=<expired|invalid_signature|bad_issuer|bad_audience|missing> path=<rota>`;
  - `access_denied user=<sub> role=<r> path=<rota> reason=<role|not_visible>`.
- Na busca, a linha `retrieval` ganha `access_tags=<n>` e `scope=<public|staff>`, sem nomes de equipe.
- Os testes de log da 001 continuam valendo, e novos testes verificam que nenhum token ou texto
  aparece.

## 3. Modelo de dados e migração

O projeto usa `ddl-auto: update` (Flyway fora de escopo, README). Todas as mudanças são **aditivas e
anuláveis**:

| Tabela | Mudança |
|---|---|
| `tickets` | **+** `requester_id`, `requester_username`, `requester_role`, `access_teams` (`jsonb`, lista), `reviewer_username`. `customer_id` continua existindo e recebe `requester_id` nos chamados novos. `reviewer_id` passa a ser `sub`. |
| `audit_events` | **nova** (§2.8), índice em `(ticket_id)` e `(occurred_at)` |
| `langchain_pg_embedding` | sem mudança de schema. `cmetadata` ganha `visibility`, `teams` e `access_tags` na (re)ingestão. |

Dados existentes:
- **Chamados antigos:** `requester_id` nulo → regra de legado do §2.4.
- **Auditoria:** começa vazia, sem preenchimento retroativo (Q5).
- **Base antiga:** invisível até `python -m app.rag.reindex kb` (D3). Os 19 documentos atuais recebem
  *front matter* `PUBLICO`.

Novos documentos (Q3), com marcadores únicos para os testes de vazamento:

| doc_id | Categoria | Visibilidade | Marcador |
|---|---|---|---|
| `atlas-desbloqueio-administrativo` | ACESSO_SENHA | INTERNO | `ATL-ADM-7731` |
| `vpn-concentrador-n2` | REDE_VPN | EQUIPE `infraestrutura` | `CONC-N2-4471` |
| `mfa-reset-administrativo` | ACESSO_SENHA | EQUIPE `acessos` | `MFA-ADM-5590` |

O `test_kb.py` passa a aceitar de 15 a 25 documentos e verifica o *front matter* de todos.

## 4. Mudanças de contrato (detalhe da seção 8 da spec)

| # | Antes | Depois | Compatibilidade |
|---|---|---|---|
| C1 `ticket.created` | `{ticketId, subject, body, channel, customerId, createdAt}` | Igual, com `customerId` = `sub` do solicitante **+** `accessContext: {role: "CLIENTE"\|"ATENDENTE"\|"SUPERVISOR", teams: [string]}` | Python: `access_context: dict \| None = None`; ausente ou inválido → `["public"]`. Exchange, fila, routing key e argumentos **inalterados**. |
| C2 `POST /api/tickets` | `{subject, body, customerId?, channel?}` | `{subject, body, channel?}` + Bearer | `customerId` enviado é ignorado |
| C3 `GET /api/tickets[/{id}]` | `TicketResponse` para todos | Bearer. `TicketResponse` (equipe) ou `CustomerTicketResponse` (cliente). Não visível → 404. | Frontend implantado junto |
| C4 `POST /api/tickets/{id}/review` | `{action, text?, reviewerId?}` | `{action, text?}` + Bearer (ATENDENTE ou SUPERVISOR) | `reviewerId` enviado é ignorado |
| C5 `POST /v1/tickets/{id}/review` (IA) | `{action, text?, reviewerId?}` | Mesmo corpo, com `reviewerId` **obrigatório** (preenchido pelo backend com `sub`) + `Authorization: Bearer SERVICE_TOKEN` | Implantação conjunta. Checkpoints antigos são retomados normalmente (CA-31). |
| C6 `POST /v1/kb/ingest` (IA) | `{docId, title, category, content}` | **+** `visibility` (obrigatório), `teams` (obrigatório se EQUIPE) + Bearer de serviço | Não há chamador no backend. A CLI de ingestão usa o *front matter*. |
| C7 `ticket.triaged` | — | **sem mudança** (o teste de contrato da 001 continua passando) | — |
| C8 novos | — | `GET /api/me`, `GET /api/metrics`, `GET /api/tickets/{id}/audit` | Aditivos |

**Testes de contrato:**
- Java (`EventsContractTest`) serializa `TicketCreatedEvent` e compara as chaves com o JSON de exemplo
  `contracts/ticket-created.json`, que fica na raiz do repositório.
- Python (`test_contracts.py`) lê **o mesmo arquivo** e valida o parse e as `access_tags`.
- O C5 tem teste semelhante para o corpo da revisão.

**Ordem de implantação:**
1. Subir o Keycloak.
2. Subir o ai-service (aceita o formato antigo e o novo).
3. Subir o backend.
4. Subir o frontend.
5. Reindexar a base (R1).

As mensagens antigas que estiverem na fila são consumidas pelo Python novo como "só PÚBLICO".

## 5. Configuração nova

**ai-service (`app/config.py` e `.env.example`):**

| Chave | Padrão | Descrição |
|---|---|---|
| `APP_ENV` | `production` | `local` libera os segredos de demonstração |
| `SERVICE_TOKEN` | *(vazio)* | Credencial do backend. Vazio → endpoints internos sempre 401, e a subida é recusada fora do `local`. |

**backend (`application.yml`):**

| Chave | Padrão | Descrição |
|---|---|---|
| `triagem.security.issuer` | `${OIDC_ISSUER:http://localhost:8180/realms/triagem}` | `iss` esperado |
| `triagem.security.jwk-set-uri` | `${OIDC_JWK_SET_URI:http://localhost:8180/realms/triagem/protocol/openid-connect/certs}` | JWKS. No compose: `http://keycloak:8080/...` |
| `triagem.security.audience` | `triagem-api` | `aud` exigido |
| `triagem.security.teams` | `infraestrutura,aplicacoes,acessos` | Equipes reconhecidas |
| `ai.service-token` | `${AI_SERVICE_TOKEN:}` | Vazio ou `dev-…` → a subida falha fora do perfil `local` |
| `spring.datasource.password` | `${SPRING_DATASOURCE_PASSWORD:}` | Vazio ou `triagem` → a subida falha fora do perfil `local` |
| `spring.rabbitmq.password` | `${SPRING_RABBITMQ_PASSWORD:}` | Vazio ou `guest` → a subida falha fora do perfil `local` |

`application-local.yml` (só demonstração): `triagem`, `guest` e `dev-service-token-somente-local`, cada
um sobrescrevível pela mesma variável de ambiente.

**compose:**
- Serviço `keycloak`: `quay.io/keycloak/keycloak:26.7.3`, porta `8180:8080`, `start-dev --import-realm`,
  volume `./keycloak:/opt/keycloak/data/import:ro`, *healthcheck* em `/health/ready` com
  `KC_HEALTH_ENABLED=true`.
- `backend` passa a depender de `keycloak`.

**frontend:** `src/environments/environment.ts`, com emissor e cliente.

O README ganha uma seção "Autenticação" com:
- os usuários de demonstração;
- como obter um token com `curl` pelo `triagem-cli`;
- a ordem de implantação e a reindexação obrigatória.

## 6. Arquivos

**backend:**
- `pom.xml`: `spring-boot-starter-security`, `-oauth2-resource-server`, `spring-security-test`,
  e `testcontainers-postgresql` (perfil `it`).
- `security/`:
  - `SecurityConfig`
  - `JwtConfig` (decoder e validadores)
  - `CurrentUser`
  - `CurrentUserResolver`
  - `Role`
  - `SecurityEventsLogger`
  - `RestAuthHandlers` (401 e 403)
  - `StartupSecretsValidator`
- `ticket/`:
  - `Ticket` (+ colunas)
  - `TicketDtos` (sem campos de identidade; `CustomerTicketResponse`)
  - `TicketAccessPolicy`
  - `TicketService` (create, list e get com o usuário; review)
  - `ReviewCommitter`
  - `TicketController`
- `audit/`:
  - `AuditEvent`
  - `AuditEventType`
  - `AuditEventRepository`
  - `AuditController`
- `metrics/`:
  - `MetricsCalculator`
  - `MetricsController`
- `me/MeController`
- `messaging/Events` (+ `AccessContext`)
- `ai/AiClient` (cabeçalho de serviço; `ReviewCall` próprio com `reviewerId`)
- `application.yml`
- `application-local.yml`
- `src/test/...` (§7)

**ai-service:**
- `app/auth/__init__.py`
- `app/auth/access.py`
- `app/auth/service_token.py`
- `app/rag/visibility.py`
- `app/rag/ingest.py` (*front matter*, metadados)
- `app/rag/retriever.py` e `app/rag/lexical.py` (filtro de tags)
- `app/graph/state.py` e `app/graph/nodes.py` (`access_tags`)
- `app/worker.py`
- `app/schemas.py` (`access_context`, `KbDocument.visibility/teams`, `ReviewRequest.reviewer_id` obrigatório)
- `app/main.py` (dependência de serviço, validação de subida)
- `app/config.py`
- `evals/run_retrieval_eval.py` (`--scope`, contagem de vazamentos)
- `kb/**` (*front matter* + 3 documentos)
- `tests/...`

**frontend:**
- `package.json` (`angular-oauth2-oidc`, karma e jasmine)
- `angular.json` (alvo `test`)
- `karma.conf.js`
- `src/environments/*`
- `core/auth.service.ts`
- `core/auth.guard.ts`
- `core/auth.interceptor.ts`
- `core/api.service.ts`
- `core/models.ts`
- `auth/login.component.ts`
- `auth/forbidden.component.ts`
- `metrics/metrics.component.ts`
- `tickets/*` (sem identidade; visão por papel; histórico)
- `app.config.ts`, `app.routes.ts` e `app.component.ts`
- `nginx.conf` (inalterado)

**raiz:**
- `docker-compose.yml`
- `keycloak/realm-triagem.json`
- `contracts/ticket-created.json`
- `contracts/review-call.json`
- `.env.example`
- `README.md`
- `CLAUDE.md` (comandos e arquitetura com o Keycloak)

## 7. Estratégia de testes

| Camada | O quê | Sem infra? |
|---|---|---|
| **Java: validação de JWT** (`JwtValidationTest`) | Decoder real com os mesmos validadores de produção sobre um par RSA gerado no teste. Tokens expirado, com assinatura adulterada, `iss` errado, `aud` errado e sem token → 401, com corpo idêntico (CA-01, CA-02). Token válido → 200. | Sim |
| **Java: matriz de autorização** (`AuthorizationMatrixTest`, `@WebMvcTest` + `jwt()` do spring-security-test, repositórios simulados) | Parametrizada com todos os endpoints × {anônimo, cliente dono, cliente não dono, atendente cobrindo, atendente não cobrindo, supervisor, token sem papel, token com 2 papéis} → status esperado (CA-07, CA-09, CA-10, CA-13, CA-25-403, CA-28). | Sim |
| **Java: identidade** | Corpo com `customerId` ou `reviewerId` forjado → ignorado (CA-05, CA-11). Evento publicado com `accessContext` do token. | Sim |
| **Java: projeção** | Cliente não recebe `suggestedReply`, `sources`, `confidence` nem `reviewerId`. `finalReply` aparece só quando `RESOLVED` (CA-08). | Sim |
| **Java: `TicketAccessPolicy` e `MetricsCalculator`** | Testes unitários puros. Métricas com o cenário do CA-25. | Sim |
| **Java: contrato** | `TicketCreatedEvent` e `ReviewCall` contra `contracts/*.json`. | Sim |
| **Java: segredos** | Contexto fora do perfil `local` com token `dev-…` ou vazio → falha de subida, sem ecoar o valor (CA-30). | Sim |
| **Java: atomicidade** (`ReviewAtomicityIT`, perfil Maven `it`, Testcontainers) | Falha simulada ao salvar a auditoria → status inalterado no banco (CA-12). | Docker; fora do `mvn verify` padrão |
| **Python: `access.py`** | Tabela de contextos: ausente, malformado, papel desconhecido, equipes inválidas, injeção no nome da equipe → tags esperadas (CA-17, CA-18). | Sim |
| **Python: retriever (unit)** | O filtro vetorial contém o `$or` de tags. O lexical recebe `access_tags`. Lista vazia ou ausente → erro. Todas as tentativas (pós-reescrita) passam as tags. | Sim |
| **Python: grafo e worker** | Evento sem `accessContext` → `["public"]` no estado. Nenhum nó escreve `access_tags`. Texto de injeção não muda as tags. | Sim |
| **Python: ingestão e visibilidade** | *Front matter* válido e inválido (CA-14). Metadados de `access_tags`. API 422. | Sim |
| **Python: serviço** | `/v1/*` sem token, com token errado ou com token vazio configurado → 401. `/health` aberto (CA-21). | Sim |
| **Python: subida** | `APP_ENV=production` com token `dev-…` ou vazio → recusa, sem ecoar o valor (CA-30). | Sim |
| **Python: logs** | Linha `retrieval` com `scope` e contagem. Nenhum token, cabeçalho ou texto (CA-26 parcial). | Sim |
| **Python: vazamento (integração `db`)** `test_access_db.py` | Coleção isolada com os 3 documentos marcados + públicos. Para cada escopo (cliente, atendente de `aplicacoes`, atendente de `infraestrutura`, supervisor, sem contexto) × modo (`vector`, `hybrid`) × reescrita: o conjunto de documentos devolvidos ⊆ permitido, e os marcadores proibidos estão ausentes. Paridade entre ramos. Trechos sem `access_tags` invisíveis (CA-15, CA-16, CA-19, CA-20). | Postgres |
| **Python: vazamento ponta a ponta no grafo (integração `db`)** | Grafo completo em `FAKE_LLM` com chamado de cliente citando os três marcadores. Espiões em `llm.grade`, `llm.draft` e `llm.verify` capturam **tudo** o que foi enviado ao modelo. Os marcadores não aparecem em `docs`, `sources`, `draft`, `final_reply` nem nas chamadas ao modelo. O rascunho falso inclui o `snippet`, então o teste tem dentes (CA-15). | Postgres |
| **Frontend** (Karma + ChromeHeadless em contêiner) | `authGuard` (redireciona com `returnUrl`), `roleGuard`, `authInterceptor` (anexa só em `/api`; 401 → login expirado; 403 → sem permissão), `LoginComponent` (mensagem expirada), lista e detalhe (ações escondidas para cliente; nenhuma requisição carrega `customerId` ou `reviewerId`, via `HttpTestingController`), métricas (CA-22, CA-23, CA-24). | Sim (Chromium no contêiner) |
| **E2E (Fase 5)** | Stack com Keycloak e `FAKE_LLM`. Script `curl` com tokens do `triagem-cli`: matriz resumida, vazamento com chamado real de cliente, revisão por atendente com `reviewerId` forjado, auditoria, métricas, `grep` nos logs de todos os serviços por tokens, senhas e texto (CA-26, CA-27, CA-31). | Docker |
| **Desempenho (Fase 5)** | Baseline **antes** (stack atual, sem segurança) e depois: p95 de `GET /api/tickets/{id}` com 200 requisições. Avaliação de recuperação com `--scope cliente` (não regressão da 001) e `--scope staff` (informativo) (CA-29, R9). | Docker |

A avaliação (`run_retrieval_eval`) ganha `--scope {staff,cliente}`, com padrão `staff`, que tem todas
as tags. Ela também registra `leaks`: quantos documentos fora do escopo apareceram, e a meta é **0**
nos dois escopos.

**Não regressão da 001 (revisado na Fase 4, aprovado).** A medição é feita no escopo **`cliente`**,
cujo conjunto elegível são os mesmos 19 documentos públicos da 001. Nas 48 consultas originais, as
posições de cada modo têm de ser **idênticas** às de `evals/results/fake-run1.json` da 001. Isso
implica a híbrida com hit@5 = 0,8125, que cumpre o ≥ 0,80 do CA-17 da 001.

O escopo **`staff`** (22 documentos) é **informativo**. No modo simulado o vetor é ruído por hash, e os
3 documentos novos entram como candidatos aleatórios e mudam a fusão até em consultas de outras
categorias. A medição foi: híbrida com hit@5 de 0,708 nas 48 originais, e 11 consultas com posição
diferente. Por isso o `staff` não serve como critério de não regressão no modo simulado.

## 8. Riscos (técnicos, além dos da spec) e mitigação

| ID | Risco | Mitigação |
|---|---|---|
| PR1 | `iss` diferente entre o navegador e o backend (`localhost` × `keycloak`) | `KC_HOSTNAME` fixo + JWKS pelo backchannel (§2.1). Teste E2E de ponta a ponta. |
| PR2 | O comportamento *lax* do jsonpath mudar, ou o PGVector mudar a tradução de `$eq` | Versão do `langchain-postgres` fixada (001). Teste de integração de paridade. Fallback documentado: o ramo vetorial com SQL próprio. |
| PR3 | Logs de `DEBUG` do Spring Security vazarem o token | Nível fixo em `INFO` no `application.yml` + teste que sobe o contexto e confere o nível |
| PR4 | Karma/Chromium pesado ou instável no contêiner | Imagem `node:20` + `apt-get install chromium`. Se for inviável, **parar e propor** a troca de *runner* (Jest), conforme a regra de desvio do plano. |
| PR5 | Keycloak lento para subir derruba o backend (JWKS indisponível) | O decoder busca o JWKS de forma preguiçosa, na primeira requisição, e o compose usa `depends_on: service_healthy` |
| PR6 | Divergência IA × backend se o commit falhar depois da retomada (§2.8) | Pré-existente. Documentado. Outbox fora de escopo. |
| PR7 | Biblioteca OIDC do Angular incompatível com a versão 19 | Versão 19.x fixada. Se falhar, PKCE manual pequeno, com parada para aprovação. |

## 9. Rollback

- **Código:** reverter o merge e reimplantar as imagens anteriores. As colunas e a tabela novas são
  anuláveis e ignoradas pela versão antiga, então não é preciso restaurar backup (RNF-10).
- **Efeito do rollback:** a versão antiga **não filtra** por `access_tags` e **não autentica**. A
  API volta a ficar aberta, e os documentos INTERNO e EQUIPE voltam a ser recuperáveis por qualquer
  chamado. Antes de reverter, quem opera precisa:
  - remover os 3 documentos restritos da base (`DELETE` por `doc_id`, comando no README); ou
  - aceitar a exposição.
- **Não existe chave de configuração para desligar a autenticação nem o filtro de acesso.** Isso é
  intencional: um interruptor desses violaria o princípio 8.
- **Busca:** o `SEARCH_MODE=vector` da 001 continua funcionando como reversão de qualidade, com o
  filtro de acesso mantido.
