# Triagem inteligente de chamados

Angular + Java (Spring Boot) + Python (LangGraph/LangChain, RAG com pgvector) + RabbitMQ + Postgres.

```
Angular ──REST──► Java (Spring Boot) ──ticket.created──► Python (worker + LangGraph)
   ▲                  ▲   │                                   │
   │                  │   └──── POST /v1/tickets/{id}/review ─┤ (retoma o grafo pausado)
   └──── polling ─────┴──────────── ticket.triaged ◄──────────┘
```

## Subir tudo

```bash
cp .env.example .env              # FAKE_LLM=true roda sem chave de API
docker compose up --build

# indexar a base de conhecimento de exemplo (uma vez)
docker compose exec ai-service python -m app.rag.ingest kb
```

- Frontend: http://localhost:4200
- API Java: http://localhost:8080/api/tickets
- Serviço de IA: http://localhost:8000/docs
- RabbitMQ: http://localhost:15672 (guest/guest)

Teste rápido pela API:

```bash
curl -X POST localhost:8080/api/tickets -H 'Content-Type: application/json' \
  -d '{"subject":"VPN não conecta","body":"Desde hoje a VPN dá erro de autenticação ao entrar na rede."}'
# alguns segundos depois:
curl localhost:8080/api/tickets
# aprovar a sugestão:
curl -X POST localhost:8080/api/tickets/T-xxxxxxxx/review -H 'Content-Type: application/json' -d '{"action":"approve"}'
```

Um chamado sem relação com a base (ex.: "Dúvida sobre férias") passa por 2 reescritas de busca e é escalado.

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

## Desenvolvimento local

```bash
# Python (testes não precisam de Postgres nem de chave)
cd ai-service && pip install -r requirements-dev.txt && pytest
python -m evals.run_eval

# Java
cd backend && mvn spring-boot:run     # precisa de Postgres e RabbitMQ (docker compose up postgres rabbitmq)

# Angular
cd frontend && npm install && npm start   # proxy /api → localhost:8080
```

## Limitações conhecidas (próximos passos)

- Sem autenticação (JWT/OIDC e papéis ATENDENTE/SUPERVISOR no Spring Security).
- Busca apenas vetorial; falta híbrida (BM25/tsvector) e reranking.
- Publicação do evento sem Outbox; schema via `ddl-auto: update` (trocar por Flyway).
- Worker roda no mesmo processo da API Python; em produção, separar (o checkpointer no Postgres permite).
- Frontend usa polling a cada 3 s; trocar por SSE/WebSocket.
- Mascaramento de PII é por regex (CPF, e-mail, telefone); revisar para o seu domínio.
- Avaliação: `evals/` só mede classificação; adicionar métricas de RAG (RAGAS/LangSmith/Langfuse).
