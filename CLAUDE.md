# CLAUDE.md — Constituição do projeto

Triagem inteligente de chamados de service desk. Este arquivo vale para qualquer pessoa ou agente que
altere o repositório. Em conflito com outra instrução, os **princípios inegociáveis** prevalecem.

## Arquitetura

O **frontend Angular** (`frontend/`) conversa por REST com o **backend Spring Boot** (`backend/`), dono
do ciclo de vida do chamado (JPA/Postgres). Ao criar um chamado, o backend publica `ticket.created` na
exchange `triagem` do **RabbitMQ**. O **ai-service Python** (`ai-service/`, FastAPI + worker pika)
consome a fila e executa um grafo **LangGraph**: mascarar PII → classificar → RAG (pgvector) → avaliar
trechos → (reescrever consulta) → rascunho → verificação → pausa em `human_review` (`interrupt`) ou
escalonamento. O resultado volta em `ticket.triaged`. A decisão do atendente chega ao Python via
`POST /v1/tickets/{id}/review`, que retoma o grafo (checkpoint no Postgres, `thread_id = ticketId`).
O Postgres (imagem `pgvector/pgvector:pg16`) guarda chamados, checkpoints do grafo e a base vetorial.

**Identidade e permissão (spec 002):** o **Keycloak** (realm `triagem`, porta 8180) autentica; a tela usa
código + PKCE (`angular-oauth2-oidc`, sessão em `sessionStorage`) e o backend é *resource server* JWT
(papel único CLIENTE/ATENDENTE/SUPERVISOR e equipes derivados do token; `TicketAccessPolicy` decide quem vê
cada chamado; 404 idêntico para não visível). Na abertura, o backend fixa o contexto de acesso do
solicitante e o envia em `ticket.created` (`accessContext`); o Python o converte em `access_tags` e filtra a
busca **na consulta**. Backend → Python em `/v1/*` usa o token de serviço (`SERVICE_TOKEN`/`AI_SERVICE_TOKEN`).
Revisão, abertura e triagem gravam `audit_events`. Contratos compartilhados ficam em `contracts/`.

## Comandos

```bash
# Stack completa (FAKE_LLM=true no .env roda sem chave de API)
cp .env.example .env
docker compose up --build
docker compose exec ai-service python -m app.rag.reindex kb   # (re)indexar a base (obrigatório após a 002)
scripts/e2e-auth.sh                        # ponta a ponta com login (stack de pé, FAKE_LLM=true)
# usuários de demonstração (senha demo-somente-local): cliente.ana, cliente.bruno, atendente.carla,
# atendente.diego, supervisor.eva — token por curl via cliente triagem-cli (ver README, "Autenticação")

# ai-service (Python 3.12) — testes não precisam de Postgres, RabbitMQ nem chave
cd ai-service && pip install -r requirements-dev.txt && pytest
cd ai-service && pytest -m db              # integração (vazamento, filtro de acesso): Postgres do compose
cd ai-service && python -m evals.run_eval

# backend (Java 21 / Maven) — testes sem Postgres, RabbitMQ nem Keycloak (JWT de teste)
cd backend && mvn -q verify
cd backend && mvn -q verify -Pit           # + Testcontainers (Postgres real; requer Docker)
cd backend && mvn spring-boot:run -Dspring-boot.run.profiles=local   # requer: docker compose up -d postgres rabbitmq keycloak

# frontend (Node 20+ / Angular 19)
cd frontend && npm install && npx ng build
cd frontend && npm test -- --watch=false --browsers=ChromeHeadlessCI
cd frontend && npm start                   # proxy /api -> localhost:8080
```

Sem o perfil `local` (backend) ou com `APP_ENV` diferente de `local` (ai-service), a subida recusa segredos
ausentes ou de demonstração; isso é intencional (princípio 4).

Sem Python/Node no host, rode em contêiner (Git Bash no Windows). Os testes Python leem `contracts/` na raiz,
por isso o comando monta o repositório inteiro:

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W):/src" -w /work python:3.12-slim \
  sh -c "cp -r /src/ai-service /src/contracts /work/ && cd /work/ai-service \
         && pip install -q -r requirements-dev.txt && pytest"
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W)/frontend:/src" -w /work node:20 \
  sh -c "cp -r /src/. /work && npm install && npx ng build"
# testes do frontend (Karma + Jasmine, Chromium headless sem sandbox no contêiner)
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W)/frontend:/src" -w /work -e CHROME_BIN=/usr/bin/chromium node:20 \
  sh -c "apt-get update -qq && apt-get install -y -qq chromium >/dev/null && cp -r /src/. /work && npm install \
         && npm test -- --watch=false --browsers=ChromeHeadlessCI"
```

Ao testar a API com `curl` no Windows, envie o JSON de um arquivo UTF-8 (`--data-binary @arquivo.json`);
acentos na linha de comando chegam como Latin-1 e o backend responde 400.

## Convenções

- **Commits:** Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`), um
  assunto por commit, referenciando o requisito quando houver (ex.: `feat(rag): fusão RRF (RF-03)`).
- **Idioma:** pt-BR em UI, mensagens ao usuário, logs, docs, specs e commits; **inglês em
  identificadores** (classes, funções, variáveis, colunas, chaves de configuração).
- **Branches:** `feat/NNN-slug` para features com spec em `specs/NNN-slug/`.
- **Spec-Driven Development:** toda feature nasce em `specs/NNN-slug/` com `spec.md` (o quê/por quê,
  sem tecnologia) → `plan.md` (como) → `tasks.md` (passos pequenos, um commit cada). Código só depois
  dos três aprovados. Implementação em TDD: teste falhando → código → teste verde.
- **Configuração** nova entra em `ai-service/app/config.py` (Python) ou `application.yml` (Java), com
  default seguro e documentada no `.env.example` e no README.

## Princípios inegociáveis

1. **Contratos só mudam via spec.** O JSON entre Java e Python é camelCase (`CamelModel` em
   `ai-service/app/schemas.py` ↔ records em `backend/.../messaging/Events.java` e `ai/AiClient.java`).
   Nomes de exchange/fila/routing key e seus argumentos (`worker.py` ↔ `RabbitConfig.java`) e os
   endpoints REST são contratos: qualquer alteração exige spec aprovada e mudança nos dois lados.
2. **Texto de chamado é entrada não confiável.** Assunto e corpo podem conter prompt injection: vão ao
   LLM apenas como dado delimitado, nunca como instrução, e nunca disparam ação (ferramenta, consulta,
   mudança de status) sem passar pela revisão humana. O mesmo vale para documentos da base.
3. **PII mascarada antes do LLM.** Todo texto de chamado passa por `app/pii.py` antes de qualquer
   chamada a LLM ou embedding externo; o texto original nunca sai do estado interno.
4. **Nenhum segredo em código; nada sensível em logs.** Segredos (chaves de API, chaves de assinatura
   de token, senhas, credenciais de cliente) chegam **só por variável de ambiente**/`.env` (que não é
   versionado). Os únicos valores fixos no repositório são os de demonstração, marcados como tais, e eles
   não servem fora do ambiente local. **Nunca logar** tokens (nem parciais), cabeçalhos `Authorization`,
   senhas, PII, conteúdo de `.env` nem **texto de chamado**, mascarado ou não. Logs registram
   identificadores, contagens, chaves de filtro e motivos de decisão, nunca valores sensíveis.
5. **Toda feature tem testes, e o modo `FAKE_LLM` continua funcionando sem chave de API.** A suíte de
   testes roda offline e de forma determinística (sem rede, sem LLM real, sem Postgres quando possível).
6. **Escopo é a spec.** Mudança fora do escopo exige atualizar a spec (e o plano) primeiro, com
   aprovação, antes do código.
7. **Identidade vem do token, no servidor.** Quem é o usuário, seus papéis, sua equipe e o dono de um
   chamado são derivados **no servidor**, a partir do token validado (assinatura, emissor, público e
   validade). Campos enviados pelo cliente (corpo, query string, cabeçalhos próprios, como `reviewerId`
   ou `customerId`) nunca definem identidade nem permissão. Quando chegam, são ignorados ou rejeitados.
   Serviços internos recebem o contexto de permissão do serviço que autenticou o usuário, nunca do
   texto do chamado.
8. **Negar por padrão.** Todo endpoint exige autenticação, salvo exceção explícita e justificada na
   spec (ex.: verificação de saúde). Toda regra de acesso é uma lista de permissões: o que não foi
   concedido a um papel ou ao dono do recurso é negado. Na busca, a ausência de contexto de permissão
   resulta no **nível mais restrito** (só conteúdo público), nunca em "sem filtro". Uma falha ao avaliar
   uma permissão resulta em negação.
9. **O LLM nunca decide permissões.** Autorização é código determinístico, fora do grafo de LLM.
   Filtros de visibilidade são aplicados **na consulta** (filtro de metadados antes de qualquer
   ranqueamento), nunca depois, e nunca a partir do texto do chamado ou da saída de um modelo. Conteúdo
   que o solicitante não pode ver não entra no contexto do LLM. Assim, ele não aparece em fonte, em
   trecho nem em resposta sugerida.
