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
# base já indexada antes da busca híbrida? rode uma vez: python -m app.rag.reindex kb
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

Um chamado sem trechos relevantes passa por 2 reescritas de busca e é escalado. No modo `FAKE_LLM`, a avaliação de
relevância é uma heurística (qualquer palavra de 5+ letras em comum com o trecho), então chamados fora do escopo como
"Dúvida sobre férias" podem receber uma sugestão em vez de serem escalados; com LLM real, o `grade` filtra esses casos.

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
# coleção: kb_fake | trechos: 19 | document_tsv nulos: 0 | duplicatas: 0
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

Mede hit@1/3/5, MRR@5 e latência (média/p95) sobre `evals/retrieval_dataset.jsonl` (48 consultas, metade em
paráfrase). Resultados e análise: [specs/001-busca-hibrida/results.md](specs/001-busca-hibrida/results.md).

## Desenvolvimento local

```bash
# Python (testes padrão não precisam de Postgres nem de chave)
cd ai-service && pip install -r requirements-dev.txt && pytest
pytest -m db       # integração: exige o Postgres do compose (DATABASE_URL)
pytest -m rerank   # reordenação real: exige requirements-rerank.txt e baixa o modelo
python -m evals.run_eval              # classificação
python -m evals.run_retrieval_eval    # recuperação (exige Postgres)

# Java
cd backend && mvn spring-boot:run     # precisa de Postgres e RabbitMQ (docker compose up postgres rabbitmq)

# Angular
cd frontend && npm install && npm start   # proxy /api → localhost:8080
```

## Limitações conhecidas (próximos passos)

- Sem autenticação (JWT/OIDC e papéis ATENDENTE/SUPERVISOR no Spring Security).
- Filtros por cliente/equipe: a busca já aceita e respeita filtros genéricos de metadados, mas o chamado ainda não
  envia esses campos (exige mudança de contrato com o backend; próxima spec).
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
