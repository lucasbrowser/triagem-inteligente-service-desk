# Plano técnico — 001 Busca híbrida com reordenação e avaliação

| Campo | Valor |
|---|---|
| Spec | [spec.md](spec.md) (aprovada, v2, decisões D1–D5) |
| Status | **Rascunho — aguardando aprovação** |
| Módulo | `ai-service` (sem mudanças em `backend/` e `frontend/`) |

## 1. Visão geral

```
                      texto mascarado (consulta) + filtros {category?, ...}
                                         │
                         embed_query (1x) ┤
                  ┌──────────────────────┴───────────────────────┐
           ramo vetorial                                   ramo lexical
   PGVector.similarity_search_with_      SQL próprio: tsquery OR segura sobre a coluna
   score_by_vector(N, filter)            gerada document_tsv (GIN), cmetadata @> filtros,
   → (id, rank, similaridade)            ts_rank_cd + similaridade cosseno → (id, rank, sim)
                  └──────────────────────┬───────────────────────┘
                              fusão RRF (k=60), desempate estável
                                         │
                       reranker local opcional (top-M, timeout)
                                         │ falha/timeout → mantém ordem da fusão
                                   corta em top_k
                                         │
           [{doc_id, title, snippet, content, score=similaridade cosseno}]  ← formato atual
```

- `SEARCH_MODE=vector` executa **exatamente** o código atual (CA-12, rollback).
- `SEARCH_MODE=hybrid` é o novo padrão (D5).
- Os nós do grafo (`app/graph/nodes.py`) não mudam. Continuam chamando `retriever.search(query, category=...)`.

## 2. Decisões técnicas e alternativas

### 2.1 Onde guardar o `tsvector`

**Escolha:** uma **coluna gerada** `document_tsv tsvector GENERATED ALWAYS AS (to_tsvector('public.pt_unaccent', coalesce(document,''))) STORED` na própria tabela `langchain_pg_embedding`, com índice GIN.

| Alternativa | Por que não |
|---|---|
| Tabela separada `kb_lexical`, mantida por trigger ou escrita dupla | Mais peças. A escrita dupla pode divergir (RF-10). O trigger duplica o que a coluna gerada já faz. |
| Migrar para `PGVectorStore` (langchain-postgres v2) com `HybridSearchConfig` | Usa outro schema (uma tabela por store, metadados em colunas), API assíncrona e outro formato de filtro. Exigiria migrar e reindexar tudo. A fusão padrão é soma ponderada de scores normalizados, e não teríamos controle de `unaccent`, da pontuação (D1), do reranker nem do log por etapa. Fica como evolução futura. |
| Calcular `to_tsvector` na hora da consulta, sem coluna | Varre a tabela inteira a cada busca. Não escala e não usa índice. |

**Por que a coluna gerada resolve bem:**
- Atualiza-se na mesma linha e na mesma transação de qualquer `INSERT` ou `UPSERT` feito pelo PGVector. Por isso o RF-10 fica garantido por construção: não existe trecho em uma busca e ausente na outra.
- O `ALTER TABLE ... ADD COLUMN ... STORED` preenche as linhas já existentes. A "reindexação lexical" de uma base antiga acontece na própria migração, sem gerar embeddings de novo.
- O PGVector usa um modelo SQLAlchemy com colunas explícitas, então ignora a coluna extra. Isso precisa ser verificado por teste de integração (T07, T08, T09).

**Dependência:** o plano depende do schema do `langchain-postgres`. Fixar `langchain-postgres>=0.0.19,<0.1` (hoje sem teto).

### 2.2 Configuração de texto em português

```sql
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE TEXT SEARCH CONFIGURATION public.pt_unaccent (COPY = pg_catalog.portuguese);
ALTER TEXT SEARCH CONFIGURATION public.pt_unaccent
  ALTER MAPPING FOR hword, hword_part, word WITH unaccent, portuguese_stem;
```

- Tira acentos antes do stemming: "autenticação" e "autenticacao" casam (RF-01). O stemming faz "conecta" e "conectar" casarem (CA-02).
- Números e códigos (`int`, `uint`, `numword`) continuam mapeados como na config `portuguese`. "809" e "0x800ccc0e" viram lexemas (CA-01).
- `to_tsvector(regconfig, text)` é `IMMUTABLE`, o que é obrigatório numa coluna gerada.
- Alternativa descartada: config `simple` com `unaccent`. Sem stemming, o CA-02 falharia.

### 2.3 Consulta lexical segura (RNF-06)

```sql
WITH q AS (
  SELECT NULLIF(string_agg(quote_literal(lexeme), ' | '), '')::tsquery AS tsq
  FROM unnest(to_tsvector('public.pt_unaccent', :query))
)
SELECT e.id, e.document, e.cmetadata,
       ts_rank_cd(e.document_tsv, q.tsq, 1)       AS lex_score,
       1 - (e.embedding <=> CAST(:qvec AS vector)) AS similarity
FROM langchain_pg_embedding e, q
WHERE q.tsq IS NOT NULL
  AND e.collection_id = :collection_id
  AND e.cmetadata @> CAST(:filters AS jsonb)
  AND e.document_tsv @@ q.tsq
ORDER BY lex_score DESC, e.id ASC
LIMIT :n;
```

- **O texto do chamado entra só como parâmetro ligado (`:query`).** Ele passa pelo parser de texto do Postgres e vira lexemas normalizados. Cada lexema é escapado com `quote_literal` e unido por `|` (OU). Aspas, `!`, `&`, `:*`, `<->` e `or` no texto não chegam como operadores (CA-03).
  - `websearch_to_tsquery` foi descartado porque interpreta aspas, `-` e `or` vindos do usuário.
  - `plainto_tsquery` foi descartado porque faz E de todos os termos, e chamados longos zerariam o recall.
- Só stopwords ou só símbolos produzem um `tsq` nulo, e a lista volta vazia sem erro (CA-03).
- `ts_rank_cd(..., 1)` normaliza pelo log do tamanho do trecho. Empate é resolvido por `id`, o que dá determinismo (RNF-03).
- `similarity` é calculada **aqui mesmo**, pela mesma fórmula do PGVector (`1 - cosine_distance`). Assim um trecho vindo só do ramo lexical também tem a pontuação da D1 (RF-14, CA-21), e o valor é igual ao do ramo vetorial para o mesmo trecho (CA-22).

### 2.4 Filtros de metadados (RF-07, RF-08)

- Uma única função monta o filtro: `build_filters(category, extra: dict[str, str] | None) -> dict[str, str]`. Ela preserva a regra atual: `OUTROS` ou `None` significa sem filtro de categoria, e as reescritas chegam com `category=None` vindo do nó.
- O **mesmo dicionário** vai para os dois ramos:
  - **vetorial:** `filter=` do PGVector (igualdade em JSONB);
  - **lexical:** `cmetadata @> :filters`, que aproveita o índice GIN `jsonb_path_ops` já existente.
- O reranker recebe só os candidatos já filtrados, então não tem como introduzir trecho fora do filtro (CA-11).
- Os valores aceitos são **apenas strings**. Qualquer outro tipo gera `ValueError`, para não haver diferença de semântica entre os ramos com números ou listas.
- `retriever.search(query, category=None, k=None, filters=None)`: o parâmetro `filters` é novo, opcional e ainda não usado pelo grafo. Ele fica pronto para cliente e equipe, que são escopo de outra spec.

### 2.5 Fusão: Reciprocal Rank Fusion

**Fórmula:** `score_rrf(d) = Σ_ramos w_r / (RRF_K + rank_r(d))`, com `RRF_K=60`, `w_vector = w_lexical = 1.0` e `N=20` candidatos por ramo.

**Desempate estável (RNF-03):**
1. maior `score_rrf`;
2. menor rank no melhor ramo;
3. `id` do trecho em ordem ascendente.

**Comportamento:**
- Deduplicação por `id` de trecho (CA-04).
- Se um ramo vier vazio, a fusão degrada para a ordem do outro (CA-06).
- Um trecho bem colocado nos dois ramos vence um bem colocado em só um (CA-05).

**Alternativas descartadas:**
- **Soma ponderada de scores normalizados (min-max):** depende da escala de cada score. No modo simulado o score vetorial é ruído (Fase 0), e min-max amplificaria esse ruído.
- **Combinação aprendida:** não há dados de treino.

O RRF só usa posições, dispensa calibração e é o padrão de mercado para busca híbrida.

**Pesos:** `HYBRID_VECTOR_WEIGHT` e `HYBRID_LEXICAL_WEIGHT` ficam configuráveis (padrão 1.0). Eles **não** serão ajustados para "passar" no modo simulado (ver risco R1).

### 2.6 Reordenação refinada local (D2)

| Item | Escolha |
|---|---|
| Biblioteca | `fastembed` (`TextCrossEncoder`, ONNX Runtime em CPU), cerca de 230 MB instalada, **sem torch** |
| Modelo padrão | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`: multilíngue (treinado no mMARCO, inclui português), Apache-2.0, ~0,47 GB, registrado no `fastembed` como modelo customizado (ONNX do próprio repositório no Hugging Face). *(Revisado na T13: o `bge-reranker-v2-m3-int8` mediu p95 de 42,8 s com 20 candidatos e 11,9 s com 10.)* |
| Candidatos | top `RERANK_CANDIDATES=5` da fusão, cada um truncado em `RERANK_MAX_CHARS=512` caracteres, cortados depois em `top_k` |
| Tempo limite | `RERANK_TIMEOUT_MS=1500`, via `ThreadPoolExecutor.result(timeout)`. A thread que estourar é abandonada e o resultado é ignorado. |
| Degradação | qualquer exceção (biblioteca ausente, falha no download do modelo, timeout) mantém a ordem da fusão e gera `log.warning` sem o texto (RF-06, CA-09) |
| Ativação | `rerank_active = RERANK_ENABLED and not FAKE_LLM` (RNF-04, CA-19) |
| Instalação | dependência **opcional** em `requirements-rerank.txt`, instalada na imagem só com `--build-arg INSTALL_RERANK=true`. A imagem padrão não muda de tamanho. |
| Cache do modelo | `FASTEMBED_CACHE_PATH`, com sugestão de volume no compose. O download acontece uma vez, do Hugging Face. **Nenhum dado de chamado sai do serviço.** |

**Alternativas descartadas:**
- **`sentence-transformers` + torch:** a imagem cresce mais de 1 GB e a qualidade é equivalente.
- **`jina-reranker-v2-base-multilingual`:** licença CC-BY-NC, não comercial.
- **`ms-marco-MiniLM`:** só inglês.
- **LLM ou serviço externo como reranker:** proibido pela D2.

**Interface:** `Reranker` (Protocol) com `score(query, texts) -> list[float]`. Os testes injetam um reranker falso, sem instalar `fastembed`.

### 2.7 Pontuação devolvida (D1, RF-14)

O campo `score` passa a ser sempre `round(similarity, 4)`, calculado como hoje. A ordem da lista **não** segue o `score`. Isso será documentado no README.

### 2.8 Observabilidade (RNF-07)

**Log por recuperação:** uma linha `INFO` no logger `triagem.rag`:

```
retrieval mode=hybrid filters=[category] vector=20 lexical=7 fused=20 rerank=off|ok|timeout|error returned=5 t_embed=12ms t_vector=8ms t_lexical=3ms t_fuse=0ms t_rerank=0ms t_total=24ms
```

- Aparecem os **nomes** dos campos de filtro, nunca os valores nem o texto.
- O teste usa `caplog` e garante que a consulta não aparece no log (CA-20).

**Função interna:** `search_with_trace(...) -> (results, Trace)`. Ela devolve as latências por etapa para a avaliação. `search()` é só um invólucro fino em volta dela.

### 2.9 Robustez extra (dentro do escopo)

- **Falha do ramo lexical** (por exemplo, a coluna ainda não existe porque o schema não foi aplicado): `log.warning` e seguir só com o ramo vetorial. É o mesmo espírito do RF-04, e a triagem não cai.
- **Reingestão sem órfãos:** `ingest_document` faz upsert dos novos trechos e **depois** apaga os trechos da mesma coleção com `cmetadata->>'doc_id' = :doc_id` cujo id não está no conjunto novo. Nunca há janela em que o documento some (CA-13).
- **Ids de trecho por coleção** *(correção aprovada durante a T09)*. Formato: `{coleção}:{doc_id}:{i}`, por exemplo `kb_fake:reset-vpn:0`.
  - **Por quê:** no PGVector o `id` é chave primária **global** da tabela, e o upsert (`ON CONFLICT (id) DO UPDATE`) não altera o `collection_id`. Com o formato antigo `doc_id:i`, ingerir o mesmo documento em outra coleção sobrescrevia a linha da primeira. Isso afetava `kb` × `kb_fake` e quebrava o isolamento das coleções `eval_*` e `test_*`.
  - **Contratos:** o id do trecho é interno; o `Source` expõe só `docId`.

## 3. Schema, índices e migração

**Função idempotente** `app/rag/schema.py::ensure_lexical_schema()`, executada numa transação. Todos os passos usam `IF NOT EXISTS` ou um bloco `DO $$ ... $$` que verifica `pg_ts_config`.
1. `CREATE EXTENSION IF NOT EXISTS unaccent`
2. Configuração `public.pt_unaccent` (se não existir)
3. `ALTER TABLE langchain_pg_embedding ADD COLUMN IF NOT EXISTS document_tsv ... STORED`
4. `CREATE INDEX IF NOT EXISTS ix_embedding_document_tsv ON langchain_pg_embedding USING gin (document_tsv)`

**Quem chama:**
- o `lifespan` do FastAPI, depois de instanciar o `vector_store()`, que cria as tabelas do PGVector;
- a CLI de ingestão;
- a nova CLI de reindexação.

**Comportamento em falha:** no startup, uma falha (por exemplo, sem permissão para `CREATE EXTENSION`) gera `log.error`, e o serviço sobe com o ramo lexical degradado (§2.9). A CLI de reindexação, ao contrário, falha com código ≠ 0.

**Reindexação:** `python -m app.rag.reindex [pasta]`
1. Roda `ensure_lexical_schema()`. Na primeira execução, o `ADD COLUMN STORED` reescreve a tabela e preenche `document_tsv` de todas as linhas.
2. Se uma pasta for informada, reingere com a poda de órfãos.
3. Verifica e imprime o total de trechos na coleção, quantos estão com `document_tsv IS NULL` (deve ser 0) e se há duplicatas.

A operação é idempotente: rodar de novo não duplica nada (CA-14).

**Migração dos ids antigos (`doc_id:i`):** a reingestão (passo 2) grava os ids no formato novo `{coleção}:{doc_id}:{i}`. A poda remove do mesmo `doc_id` na coleção tudo o que não está no conjunto novo, então os ids antigos somem. Não é preciso SQL extra, mas é preciso **reingerir a pasta** ao menos uma vez depois do deploy.

**Por que não Flyway, Alembic ou `db/init.sql`:**
- O `init.sql` só roda com volume novo, e bases existentes ficariam sem migrar.
- Introduzir uma ferramenta de migração no Python é fora de escopo.
- A tabela já é criada em runtime pelo próprio PGVector, então a migração acompanha isso no mesmo lugar.

**Permissão:** no compose o usuário `triagem` é superusuário. Em produção, `CREATE EXTENSION unaccent` pode exigir um DBA. Isso fica documentado no README.

## 4. Configuração nova (`app/config.py` e `.env.example`)

| Variável | Padrão | Uso |
|---|---|---|
| `SEARCH_MODE` | `hybrid` | `vector` (comportamento antigo, rollback) ou `hybrid` |
| `RETRIEVAL_CANDIDATES` | `20` | N candidatos por ramo antes da fusão |
| `RRF_K` | `60` | constante do RRF |
| `HYBRID_VECTOR_WEIGHT` / `HYBRID_LEXICAL_WEIGHT` | `1.0` / `1.0` | pesos da fusão |
| `FTS_CONFIG` | `pt_unaccent` | configuração de texto usada na coluna e na consulta |
| `RERANK_ENABLED` | `false` | liga a reordenação (ignorado se `FAKE_LLM=true`) |
| `RERANK_MODEL` | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | modelo do `fastembed` (nativo ou registrado como customizado) |
| `RERANK_CANDIDATES` | `5` | quantos itens da fusão vão para o reranker (10 deu p95 de 1.518 ms na avaliação final; reduzido conforme R2) |
| `RERANK_MAX_CHARS` | `512` | truncamento de cada candidato antes da reordenação |
| `RERANK_TIMEOUT_MS` | `1500` | tempo limite antes de degradar |
| `KB_COLLECTION` | *(vazio)* | sobrescreve o nome da coleção. Usado pela avaliação e pelos testes de integração para isolar dados. |

`top_k=5` continua como está.

## 5. Arquivos

| Arquivo | Mudança |
|---|---|
| `ai-service/app/config.py` | novas configurações; `rerank_active`; `collection_name` respeita `KB_COLLECTION` |
| `ai-service/app/rag/store.py` | `sql_engine()` (SQLAlchemy, cacheado); `collection_id()` |
| `ai-service/app/rag/schema.py` | **novo:** `ensure_lexical_schema()` |
| `ai-service/app/rag/lexical.py` | **novo:** `lexical_search(...)` (SQL da §2.3) |
| `ai-service/app/rag/fusion.py` | **novo:** `rrf_fuse(...)`, função pura |
| `ai-service/app/rag/rerank.py` | **novo:** `Reranker`, `FastEmbedReranker` (import tardio), `apply_rerank(...)` com timeout e degradação |
| `ai-service/app/rag/retriever.py` | orquestração por modo, `build_filters`, `search_with_trace`, log; o modo `vector` mantém o código atual |
| `ai-service/app/rag/ingest.py` | poda de órfãos; chama `ensure_lexical_schema()` |
| `ai-service/app/rag/reindex.py` | **novo:** CLI de reindexação e verificação |
| `ai-service/app/main.py` | `ensure_lexical_schema()` no `lifespan` (falha leve) |
| `ai-service/requirements.txt` | `langchain-postgres>=0.0.19,<0.1` |
| `ai-service/requirements-rerank.txt` | **novo:** `fastembed>=0.9,<0.10` |
| `ai-service/Dockerfile` | `ARG INSTALL_RERANK=false` |
| `ai-service/pytest.ini` | marcador `db`; `addopts = -m "not db"` |
| `ai-service/tests/…` | testes unitários e `tests/integration/` (ver §7) |
| `ai-service/kb/<CATEGORIA>/*.md` | base ampliada para 15–20 documentos (D4) |
| `ai-service/evals/retrieval_dataset.jsonl` | **novo:** 40–60 consultas |
| `ai-service/evals/metrics.py` | **novo:** `hit_at_k`, `reciprocal_rank`, `p95` |
| `ai-service/evals/run_retrieval_eval.py` | **novo:** CLI de comparação |
| `.env.example`, `README.md` | novas variáveis, reindexação, avaliação, semântica do `score` |
| `docker-compose.yml` | volume opcional de cache do modelo (comentado) |

## 6. Impacto nos contratos

**Nenhum.**
- `Source{docId,title,snippet,score}` e `TicketTriaged` continuam iguais.
- `score` mantém a semântica (D1).
- Filas, exchanges e endpoints não mudam.

Um teste de contrato (T03) congela os nomes de campo do JSON serializado de `TicketTriaged` e `Source` (CA-18).

## 7. Estratégia de testes

| Camada | Onde | Roda | Cobre |
|---|---|---|---|
| **Unitário** (sem banco, sem rede) | `tests/test_fusion.py`, `test_rerank.py`, `test_retriever.py`, `test_filters.py`, `test_metrics.py`, `test_retrieval_dataset.py`, `test_contracts.py`, `test_config.py` | `pytest` (padrão) | CA-04–10, CA-18, CA-20, CA-24, RNF-03, RNF-04 |
| **Integração** (`@pytest.mark.db`) | `tests/integration/test_hybrid_db.py`, `test_schema_db.py`, `test_ingest_db.py` | `pytest -m db` com `DATABASE_URL` apontando para o Postgres do compose | CA-01–03, CA-11–14, CA-21, CA-22 |
| **Avaliação** | `python -m evals.run_retrieval_eval` | manual, contra o Postgres do compose | CA-15–17, CA-23 |
| **E2E** | `docker compose up`, ingestão, criação de chamado | manual (Fase 5) | CA-19 |

**Detalhes:**
- **Isolamento:** cada teste de integração usa `KB_COLLECTION=test_<uuid>` e apaga a coleção no teardown.
- **Determinismo:** embeddings falsos determinísticos (hash), `ORDER BY ... id` e desempate estável na fusão. O CA-16 é verificado rodando a avaliação duas vezes e comparando o JSON de métricas.
- **Comando no Windows sem Python no host:**

```bash
MSYS_NO_PATHCONV=1 docker run --rm --network triagem-inteligente-service-desk_default \
  -e DATABASE_URL=postgresql://triagem:triagem@postgres:5432/triagem \
  -v "$(pwd -W)/ai-service:/src" -w /work python:3.12-slim \
  sh -c "cp -r /src/. /work && pip install -q -r requirements-dev.txt && pytest -m db"
```

## 8. Avaliação (RF-11, RF-12)

**Dataset** (`evals/retrieval_dataset.jsonl`). Cada linha segue este formato:

```json
{"id":"q01","query":"...","category":null,"relevant_doc_ids":["reset-vpn"],"kind":"literal|paraphrase"}
```

`category` é aplicada como filtro só se presente; a maioria das consultas fica sem categoria, para medir a recuperação pura.

**Execução:** `python -m evals.run_retrieval_eval [--modes vector,lexical,hybrid,hybrid_rerank] [--out evals/results/<nome>.json]`

1. Ingere `kb/` numa coleção isolada (`eval_kb_fake` ou `eval_kb`), o que torna a execução independente do estado da base de produção.
2. Para cada modo e cada consulta, chama `search_with_trace`, deduplica os trechos por `doc_id` mantendo a primeira ocorrência e calcula:
   - **hit@1, hit@3 e hit@5;**
   - **MRR@5:** `1/rank` do primeiro documento relevante, ou 0 se não estiver entre os 5 primeiros;
   - **latência:** média e p95 por *nearest-rank*. Mede o total e também o total sem `t_embed`, que é o critério da D3. As 3 primeiras consultas de cada modo servem de aquecimento e não entram na medição.
3. Imprime a tabela comparativa e grava o JSON. O relatório separa as consultas `literal` e `paraphrase`.

**Sobre os modos:**
- `lexical` é diagnóstico: mostra quanto da melhora vem só dos termos.
- `hybrid_rerank` exige `fastembed`. A ferramenta de avaliação constrói o reranker **explicitamente**, mesmo com `FAKE_LLM=true`. Só assim dá para medir latência e efeito do reranker sem chave de API; o serviço em produção continua respeitando o RNF-04.

**Execução em modo real:** opcional. É a mesma CLI com `FAKE_LLM=false` e a chave configurada. Se for feita, o resultado é anexado ao `results.md`.

## 9. Riscos e mitigação

| # | Risco | Mitigação |
|---|---|---|
| R1 | **Ocorreu.** No modo simulado o ramo vetorial é ruído e o MRR híbrido ficou em 0,424, contra 0,787 do lexical e 0,141 do baseline. | Spec v3: a meta de MRR ≥ 0,60 vale só para o modo real. No modo simulado, o aceite é híbrida ≥ baseline e hit@5 ≥ 0,80. Pesos não ajustados. |
| R2 | **Ocorreu.** O `bge-v2-m3-int8` mediu p95 de 42,8 s (20 × 800) e 11,9 s (10 × 800) em CPU com 4 vCPUs. O `mmarco-mMiniLMv2-L12` mediu 1,8 s (10 × 800). | Modelo trocado, 10 candidatos truncados em 512 caracteres. Se o p95 ainda passar de 1,5 s na avaliação final, reduzir `RERANK_CANDIDATES` para 5 (ajuste de configuração). |
| R3 | Uma versão nova do `langchain-postgres` muda o schema ou passa a recriar a tabela. | Versão fixada (<0.1). Os testes de integração cobrem a convivência com a coluna gerada. |
| R4 | `CREATE EXTENSION unaccent` sem permissão em produção. | Falha leve no startup (o lexical degrada). A CLI de reindexação acusa o erro. O README traz o SQL para o DBA. |
| R5 | `ALTER TABLE ... ADD COLUMN STORED` reescreve a tabela com lock exclusivo. | Com a base atual leva milissegundos. Para bases grandes, documentar a execução em janela de manutenção. |
| R6 | A thread do reranker que estourou o timeout continua consumindo CPU. | Aceito: o worker processa um chamado por vez (`prefetch=1`). Fica documentado. |
| R7 | O `score` não acompanha a ordem (D1). | Documentado no README. |
| R8 | *(achado na T09)* Ids de trecho colidem entre coleções porque a PK do PGVector é global. A ingestão numa coleção sobrescreve outra. | Ids prefixados pela coleção (§2.9). Teste de integração de isolamento. Migração por reingestão (§3). |

## 10. Rollback

1. **Imediato, sem deploy de código:** `SEARCH_MODE=vector` e reiniciar o ai-service. Volta exatamente ao comportamento anterior (CA-12). A coluna e o índice extras não interferem.
2. **Reordenação:** `RERANK_ENABLED=false`, que já é o padrão.
3. **Remoção total do schema** (opcional):

```sql
DROP INDEX IF EXISTS ix_embedding_document_tsv;
ALTER TABLE langchain_pg_embedding DROP COLUMN IF EXISTS document_tsv;
```

   A configuração `pt_unaccent` e a extensão podem ficar; não afetam nada.
4. **Reverter o código:** `git revert` dos commits da branch. Não há mudança de contrato, então não há nada a coordenar com o backend.
