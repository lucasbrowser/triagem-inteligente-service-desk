**Título:** feat: autenticação, autorização e busca com permissão (spec 002)

## O que muda

Login com papéis (CLIENTE, ATENDENTE, SUPERVISOR) via Keycloak; API protegida por JWT com regras por papel e
por dono do chamado; revisão só por atendente/supervisor, com revisor tirado do token e trilha de auditoria;
busca na base com visibilidade aplicada **na consulta**; tela com login, guardas de rota e tratamento de
401/403; métricas para o supervisor.

Spec, plano e tarefas: [`specs/002-autenticacao-permissoes/`](specs/002-autenticacao-permissoes/) ·
resultados e rastreabilidade: [`results.md`](specs/002-autenticacao-permissoes/results.md).

### Por componente

- **Keycloak** (novo, porta 8180): realm `triagem` versionado, clientes `triagem-web` (código + PKCE) e
  `triagem-cli` (só local), 5 usuários de demonstração.
- **Backend:** *resource server* JWT; `TicketAccessPolicy` (dono / equipe por cobertura / supervisor) com
  404 idêntico para chamado não visível; `@PreAuthorize` na revisão, na auditoria e nas métricas;
  `audit_events` imutável, gravado na mesma transação da mudança; `GET /api/me`, `/api/tickets/{id}/audit`,
  `/api/metrics`; subida recusa segredos ausentes ou de demonstração fora do perfil `local`.
- **ai-service:** `access_tags` nos metadados da base (`visibility` declarada no documento); filtro de
  metadados no vetor e no lexical **antes** da fusão, a partir do `accessContext` do backend (sem contexto
  → só PÚBLICO); `/v1/*` exige o token de serviço; `/docs` só em `APP_ENV=local`.
- **Frontend:** `angular-oauth2-oidc` (sessão em `sessionStorage`), `authGuard`/`roleGuard`, interceptor
  (401 → login com aviso, 403 → `/sem-permissao`), telas sem campos de identidade, histórico e métricas
  só para supervisor; nginx sem query string nem `Referer` no log.

## Contratos (previstos na spec, com estratégia de compatibilidade)

| | Mudança | Compatibilidade |
|---|---|---|
| C1 `ticket.created` | + `accessContext` | ausente → contexto mais restrito |
| C5 revisão Java → Python | `reviewerId` passa a vir do token | mesmo campo |
| C6 `/v1/*` | + `Authorization: Bearer <SERVICE_TOKEN>` | — (exigido) |
| C8 documento da base | + `visibility` | declaração ausente ou inválida → documento recusado; trechos antigos sem tags ficam invisíveis até reindexar |

Exchange, fila e routing keys inalterados. Chamados pendentes de antes da implantação continuam revisáveis
(CA-31).

## Evidências

- **Vazamento: 0** — avaliação (3 modos × 2 escopos), grafo completo com espiões no LLM, e E2E na stack real
  (`scripts/e2e-leak.sh`, com controle positivo).
- **Sem regressão da 001:** escopo cliente, 48 consultas × 3 modos, posições idênticas.
- **p95 da API:** 21,40 ms → 26,27 ms (meta ≤ 41,40 ms).
- **Logs:** nenhum token, senha, código de autorização, marcador ou texto de chamado em nenhum serviço.
- **Testes:** ai-service 299 + 80 (db); backend 151 + 2 (Testcontainers); frontend 46. Matriz de
  autorização 7 endpoints × 8 atores.

## Como testar

```bash
cp .env.example .env            # FAKE_LLM=true
docker compose up --build
docker compose exec ai-service python -m app.rag.reindex kb   # obrigatório após a 002
scripts/e2e-auth.sh && scripts/e2e-leak.sh
```

Tela: http://localhost:4200, usuários `cliente.ana`, `atendente.carla`, `supervisor.eva` (senha de
demonstração no README, seção "Autenticação").

## Implantação e reversão

Ordem: Keycloak → ai-service → backend → frontend → reindexação (obrigatória). Colunas novas são anuláveis; a
reversão está no README ("Implantação, reindexação e reversão").

## Limitações conhecidas

Renovação silenciosa do token não exercitada ao vivo (CA-04 parcial); Keycloak fora do ar → 500 (nega);
listagem do atendente filtrada em memória; imutabilidade da auditoria só na aplicação. Detalhes em
`results.md` §7.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
