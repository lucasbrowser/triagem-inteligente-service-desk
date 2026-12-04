# Triagem inteligente de chamados

Angular + Java (Spring Boot) + Python (LangGraph/LangChain, RAG com pgvector) + RabbitMQ + Postgres.

```
            Keycloak (OIDC, :8180)
              ▲ login (código + PKCE)      ▲ chaves públicas (JWKS)
              │                            │
Angular ──REST + Bearer──► Java (Spring Boot) ──ticket.created + accessContext──► Python (worker + LangGraph)
   ▲                  ▲   │                                                          │
   │                  │   └── POST /v1/tickets/{id}/review (Bearer de serviço) ──────┤ (retoma o grafo pausado)
   └──── polling ─────┴───────────────────── ticket.triaged ◄────────────────────────┘
```

## Subir tudo

```bash
cp .env.example .env              # FAKE_LLM=true roda sem chave de API
docker compose up --build

# indexar a base de conhecimento de exemplo (uma vez; também depois de atualizar para a versão com permissões)
docker compose exec ai-service python -m app.rag.reindex kb
```

- Frontend: http://localhost:4200 (entre com um dos [usuários de demonstração](#autenticação))
- API Java: http://localhost:8080/api (exige token)
- Keycloak: http://localhost:8180 (console de administração: `admin` / `KEYCLOAK_ADMIN_PASSWORD` do `.env`)
- Serviço de IA: http://localhost:8000/docs (só com `APP_ENV=local`; `/v1/*` exigem o token de serviço; `/health` é a única rota aberta fora do local)
- RabbitMQ: http://localhost:15672 (guest/guest, só local)

Teste rápido pela API (o script [scripts/e2e-auth.sh](scripts/e2e-auth.sh) faz o fluxo completo):

```bash
KC=http://localhost:8180/realms/triagem/protocol/openid-connect/token
token() { curl -s "$KC" -d grant_type=password -d client_id=triagem-cli -d "username=$1" \
            -d password=demo-somente-local | sed 's/.*"access_token":"\([^"]*\)".*/\1/'; }
ANA=$(token cliente.ana); CARLA=$(token atendente.carla)

# no Windows, envie JSON com acentos a partir de um arquivo UTF-8
printf '%s' '{"subject":"VPN não conecta","body":"Desde hoje a VPN dá erro de autenticação."}' > novo.json
curl -X POST localhost:8080/api/tickets -H "Authorization: Bearer $ANA" \
  -H 'Content-Type: application/json' --data-binary @novo.json
# alguns segundos depois, como atendente:
curl localhost:8080/api/tickets -H "Authorization: Bearer $CARLA"
# aprovar a sugestão (o revisor vem do token; um "reviewerId" no corpo é ignorado):
curl -X POST localhost:8080/api/tickets/T-xxxxxxxx/review -H "Authorization: Bearer $CARLA" \
  -H 'Content-Type: application/json' -d '{"action":"approve"}'
```

Um chamado sem trechos relevantes passa por 2 reescritas de busca e é escalado. No modo `FAKE_LLM`, a avaliação de
relevância é uma heurística (qualquer palavra de 5+ letras em comum com o trecho), então chamados fora do escopo como
"Dúvida sobre férias" podem receber uma sugestão em vez de serem escalados; com LLM real, o `grade` filtra esses casos.

## Autenticação

Spec [002](specs/002-autenticacao-permissoes/spec.md). O Keycloak local emite tokens JWT de vida curta (5 min,
renovados automaticamente pela tela). O backend valida assinatura, emissor, público e validade em toda requisição, e
deriva do token **quem** é o usuário, seu papel e suas equipes. Campos enviados pelo cliente (`customerId`,
`reviewerId`) são ignorados. Todo endpoint exige token; o que não foi concedido a um papel é negado.

### Usuários de demonstração (só no ambiente local)

Senha de todos: `demo-somente-local` (definida em [keycloak/realm-triagem.json](keycloak/realm-triagem.json); não
serve fora daqui).

| Usuário | Papel | Equipes |
|---|---|---|
| `cliente.ana`, `cliente.bruno` | CLIENTE | — |
| `atendente.carla` | ATENDENTE | infraestrutura |
| `atendente.diego` | ATENDENTE | aplicacoes |
| `supervisor.eva` | SUPERVISOR | infraestrutura, aplicacoes, acessos |

A tela usa o cliente `triagem-web` (código + PKCE). O cliente `triagem-cli` aceita usuário e senha direto
(*direct grant*), só para `curl` e testes locais; ele não existe fora do realm de demonstração.

### Quem pode o quê

| Endpoint | CLIENTE | ATENDENTE | SUPERVISOR |
|---|---|---|---|
| `GET /api/me` | sim | sim | sim |
| `POST /api/tickets` | sim | sim | sim |
| `GET /api/tickets`, `GET /api/tickets/{id}` | só os próprios, sem sugestão, fontes nem revisor | os que suas equipes cobrem | todos |
| `POST /api/tickets/{id}/review` | 403 | os que vê | todos |
| `GET /api/tickets/{id}/audit` | 403 | 403 | sim |
| `GET /api/metrics?from=&to=` | 403 | 403 | sim (padrão: últimos 7 dias, UTC) |

Chamado que o usuário não pode ver responde **404**, igual a um inexistente. Sem token: 401. Papel ausente ou
duplicado no token: 403. A matriz completa está em
[AuthorizationMatrixTest](backend/src/test/java/com/example/triagem/security/AuthorizationMatrixTest.java).

### Visibilidade da base de conhecimento

Cada documento de `kb/` declara no início quem pode vê-lo:

```markdown
---
visibility: EQUIPE        # PUBLICO | INTERNO | EQUIPE
teams: [infraestrutura]   # obrigatório só para EQUIPE
---
```

O filtro é aplicado **na consulta** (metadados `access_tags`, antes do ranqueamento), a partir do contexto de acesso
que o backend fixa na abertura do chamado com base no token, nunca a partir do texto do chamado nem do modelo. Chamado
de cliente (ou sem contexto) recupera só PUBLICO; chamado aberto pela equipe recupera PUBLICO, INTERNO e os
documentos das próprias equipes. Trechos indexados sem `access_tags` ficam invisíveis até a reindexação.

### Implantação, reindexação e reversão

Ordem de implantação: (1) Keycloak; (2) ai-service; (3) backend; (4) frontend; (5) **reindexação obrigatória**:

```bash
docker compose exec ai-service python -m app.rag.reindex kb
```

Sem ela, a base antiga (sem `access_tags`) não é recuperada por ninguém. Mensagens antigas que estiverem na fila são
tratadas como "só PÚBLICO".

Fora do ambiente local, os serviços **recusam subir** com segredos ausentes ou de demonstração (mensagem com o nome
da variável, nunca o valor): ai-service com `APP_ENV` diferente de `local` exige `SERVICE_TOKEN`; backend sem o
perfil `local` exige `AI_SERVICE_TOKEN`, `SPRING_DATASOURCE_PASSWORD` e `SPRING_RABBITMQ_PASSWORD`. Veja
[.env.example](.env.example).

**Reversão:** reverter o merge e reimplantar as imagens anteriores; as colunas e a tabela novas são ignoradas pela
versão antiga, sem restaurar backup. **Efeito:** a versão antiga não autentica nem filtra a base; a API volta a ficar
aberta e os documentos INTERNO e EQUIPE voltam a ser recuperáveis por qualquer chamado. Antes de reverter, remova os
documentos restritos da base (ou aceite a exposição):

```bash
docker compose exec postgres psql -U triagem -d triagem -c \
  "DELETE FROM langchain_pg_embedding WHERE cmetadata->>'doc_id' IN
   ('atlas-desbloqueio-administrativo','vpn-concentrador-n2','mfa-reset-administrativo');"
```

Não existe chave de configuração para desligar a autenticação nem o filtro de acesso, de propósito.

## Modo real (com LLM)

No `.env`: `FAKE_LLM=false`, `OPENAI_API_KEY=...` (ou `LLM_PROVIDER=anthropic` + `ANTHROPIC_API_KEY`).
Os embeddings usam OpenAI; ao trocar de modo, reindexe a base (`kb` e `kb_fake` são coleções separadas).

## Grafo (ai-service/app/graph)

```
mask_pii → classify → retrieve → grade_docs ─┬─ sem docs e tentativas < 2 → rewrite_query → retrieve
                                             ├─ sem docs e tentativas = 2 → escalate → finish
                                             └─ ok → draft → verify ─┬─ confiança ≥ limiar → human_review (interrupt) → finish
                                                                     └─ baixa → escalate → finish
```

O estado é persistido no Postgres (`PostgresSaver`), com `thread_id = ticketId`. `human_review` usa `interrupt()`;
o endpoint `/v1/tickets/{id}/review` retoma com `Command(resume=...)`.

## Busca na base de conhecimento (spec [001](specs/001-busca-hibrida/spec.md))

```
consulta (PII mascarada) + filtros (categoria; pronto para cliente/equipe)
   ├─ por significado: pgvector (cosseno)                ┐
   └─ por termos: full-text em português (pt_unaccent)   ┴─ fusão RRF ─ reordenação local (opcional) ─ top_k
```

- **`SEARCH_MODE=hybrid`** (padrão): termos + significado, combinados por Reciprocal Rank Fusion. Códigos de erro,
  siglas e nomes de sistema ("erro 809", "0x800CCC0E", "ATL-503") passam a encontrar o documento certo.
- **`SEARCH_MODE=vector`**: só significado, exatamente o comportamento anterior. **Use para reverter** (basta
  reiniciar o ai-service; não precisa reindexar).
- Os mesmos filtros valem para todos os ramos **antes** da fusão e da reordenação: um trecho fora do filtro nunca é devolvido.
- **Pontuação das fontes:** o `score` exibido ao atendente ("similaridade") continua sendo a similaridade por
  significado entre o chamado e o trecho. A **ordem** das fontes vem da fusão/reordenação, então uma fonte em 1º
  lugar pode ter similaridade menor que a 2ª.
- Cada recuperação gera uma linha de log `retrieval mode=... vector=... lexical=... rerank=... t_total=...`
  (contagens e tempos; nunca o texto do chamado nem os valores dos filtros).

| Variável | Padrão | Descrição |
|---|---|---|
| `SEARCH_MODE` | `hybrid` | `hybrid` ou `vector` (rollback) |
| `RETRIEVAL_CANDIDATES` | `20` | candidatos por ramo antes da fusão |
| `RRF_K` | `60` | constante do RRF |
| `HYBRID_VECTOR_WEIGHT` / `HYBRID_LEXICAL_WEIGHT` | `1.0` / `1.0` | pesos de cada ramo na fusão |
| `FTS_CONFIG` | `pt_unaccent` | configuração de texto do Postgres (criada automaticamente) |
| `RERANK_ENABLED` | `false` | liga a reordenação local (ignorado com `FAKE_LLM=true`) |
| `RERANK_MODEL` | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | cross-encoder multilíngue (fastembed/ONNX, CPU) |
| `RERANK_CANDIDATES` | `5` | itens da fusão reordenados |
| `RERANK_MAX_CHARS` | `512` | truncamento de cada candidato |
| `RERANK_TIMEOUT_MS` | `1500` | acima disso, mantém a ordem da fusão e registra aviso |
| `KB_COLLECTION` | *(vazio)* | sobrescreve o nome da coleção (avaliação/testes) |

### Reindexar (obrigatório uma vez após atualizar)

```bash
docker compose exec ai-service python -m app.rag.reindex kb
# coleção: kb_fake | trechos: 22 | document_tsv nulos: 0 | duplicatas: 0
```

O comando é idempotente: aplica o schema da busca por termos (extensão `unaccent`, configuração `pt_unaccent`,
coluna gerada `document_tsv` e índice GIN em `langchain_pg_embedding`), reingere a pasta com ids por coleção
(`{coleção}:{doc_id}:{i}`) e remove trechos órfãos. O schema também é aplicado no startup do ai-service; se falhar,
o serviço sobe com a busca por termos desligada (só vetorial) e registra o erro.

Em bancos gerenciados, o usuário da aplicação pode não ter permissão para `CREATE EXTENSION`. Peça ao DBA:

```sql
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE TEXT SEARCH CONFIGURATION public.pt_unaccent (COPY = pg_catalog.portuguese);
ALTER TEXT SEARCH CONFIGURATION public.pt_unaccent
  ALTER MAPPING FOR hword, hword_part, word WITH unaccent, portuguese_stem;
```

Remoção total (opcional; `SEARCH_MODE=vector` já basta para reverter):

```sql
DROP INDEX IF EXISTS ix_embedding_document_tsv;
ALTER TABLE langchain_pg_embedding DROP COLUMN IF EXISTS document_tsv;
```

### Reordenação local (opcional)

Roda dentro do ai-service, em CPU, sem enviar dados a terceiros. Exige a imagem com a dependência opcional:

```bash
docker compose build --build-arg INSTALL_RERANK=true ai-service   # +~200 MB na imagem
# .env: FAKE_LLM=false, RERANK_ENABLED=true
```

O modelo (~0,5 GB) é baixado do Hugging Face no primeiro uso para `/models` (`FASTEMBED_CACHE_PATH`); monte um volume
nesse caminho para não baixar a cada recriação do contêiner. O modelo é carregado em segundo plano no startup.
Custo medido (CPU 4 vCPU): ~0,85 GB de RAM e p95 de ~1 s por chamado com 5 candidatos.

### Avaliar a recuperação

```bash
# com o Postgres do compose no ar; ingere kb/ numa coleção isolada (eval_kb_fake) e compara os modos
cd ai-service && python -m evals.run_retrieval_eval --out evals/results/minha-execucao.json
python -m evals.run_retrieval_eval --modes vector,lexical,hybrid,hybrid_rerank   # requer fastembed
```

Mede hit@1/3/5, MRR@5, latência (média/p95) e **vazamentos** (documentos restritos devolvidos fora do escopo) sobre
`evals/retrieval_dataset.jsonl` (51 consultas: as 48 da 001, metade em paráfrase, mais 3 que pedem conteúdo
restrito). `--scope staff` (padrão) ou `--scope cliente`, o escopo que reproduz a 001. Resultados:
[001](specs/001-busca-hibrida/results.md) e [002](specs/002-autenticacao-permissoes/results.md).

## Desenvolvimento local

```bash
# Python (testes padrão não precisam de Postgres nem de chave)
cd ai-service && pip install -r requirements-dev.txt && pytest
pytest -m db       # integração: exige o Postgres do compose (DATABASE_URL)
pytest -m rerank   # reordenação real: exige requirements-rerank.txt e baixa o modelo
python -m evals.run_eval              # classificação
python -m evals.run_retrieval_eval    # recuperação (exige Postgres)

# Java (testes sem Postgres, RabbitMQ nem Keycloak: tokens assinados por um par RSA de teste)
cd backend && mvn -q verify
cd backend && mvn -q verify -Pit      # + atomicidade da revisão com Postgres real (Testcontainers; requer Docker)
# rodar fora do compose: perfil local (segredos de demonstração) e Postgres, RabbitMQ e Keycloak no ar
docker compose up -d postgres rabbitmq keycloak
cd backend && mvn spring-boot:run -Dspring-boot.run.profiles=local

# Angular
cd frontend && npm install && npm start   # proxy /api → localhost:8080; login pelo Keycloak em :8180
cd frontend && npm test -- --watch=false --browsers=ChromeHeadlessCI

# Ponta a ponta com autenticação (stack de pé, FAKE_LLM=true, base reindexada)
scripts/e2e-auth.sh
```

## Limitações conhecidas (próximos passos)

- Autenticação: a tela valida as claims do `id_token` (emissor, público, validade, nonce), mas não a assinatura
  dele; quem decide o acesso é o backend, que valida a assinatura do token de acesso em toda requisição. O Keycloak
  local roda em HTTP; fora dele, use HTTPS.
- Se o Keycloak estiver fora do ar, o backend não consegue baixar as chaves públicas e responde 500 (nega; nada é
  liberado). Uma resposta 503 dedicada fica como melhoria.
- Visibilidade de chamados de atendente: a listagem filtra em memória (volume local pequeno); paginar no banco.
- Auditoria imutável na aplicação (sem `delete` nem atualização); o bloqueio no banco por *trigger* depende de
  migrações versionadas (Flyway), fora do escopo.
- Revisão: se a gravação no backend falhar depois de o Python retomar o grafo, o Python fica `RESOLVED` e o
  backend `AWAITING_REVIEW` (nova tentativa recebe 409). Correção: padrão Outbox.
- No modo `FAKE_LLM` os embeddings são aleatórios (hash): a parte "por significado" da busca é ruído e a qualidade
  da busca híbrida nesse modo vem quase só dos termos. Ver `results.md`.
- Na busca por termos, palavras acentuadas sem conteúdo ("não") não são descartadas como stopwords, porque o
  `unaccent` roda antes do filtro de stopwords.
- Publicação do evento sem Outbox; schema via `ddl-auto: update` (trocar por Flyway).
- Worker roda no mesmo processo da API Python; em produção, separar (o checkpointer no Postgres permite).
- Frontend usa polling a cada 3 s; trocar por SSE/WebSocket.
- Mascaramento de PII é por regex (CPF, e-mail, telefone); revisar para o seu domínio.
- Avaliação: `evals/` mede classificação e recuperação (hit@k/MRR); falta medir a qualidade da resposta gerada
  (fidelidade/relevância, ex.: RAGAS/LangSmith/Langfuse).
