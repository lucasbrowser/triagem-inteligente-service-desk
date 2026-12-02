# Tarefas — 001 Busca híbrida

Referências: [spec.md](spec.md) · [plan.md](plan.md)

**Regras:**
- Uma tarefa por commit (Conventional Commits, citando os RFs).
- TDD: escrever o teste, vê-lo **falhar**, implementar, vê-lo passar.
- Antes de cada commit, rodar a suíte do módulo afetado:
  - `pytest` sempre;
  - `pytest -m db` quando a tarefa tocar o banco.
- Marcar o checkbox no mesmo commit.
- **[P]** indica tarefa que pode rodar em paralelo com as outras [P] do mesmo bloco, depois das dependências.
- Se a spec ou o plano se mostrarem errados: **parar** e propor a correção antes de seguir.

---

## Bloco A — Fundação

- [x] **T01 — chore(ai-service): fixa langchain-postgres e prepara testes de integração**
  - Atende: base para RF-10 e RNF-08 (plano §2.1, §7).
  - Teste primeiro: `tests/integration/test_smoke_db.py::test_conecta_e_cria_colecao_isolada` (`@pytest.mark.db`). Usa a fixture `isolated_collection` (`KB_COLLECTION=test_<uuid>`, teardown apaga a coleção).
  - Feito quando:
    - `requirements.txt` tem `langchain-postgres>=0.0.19,<0.1`;
    - `pytest.ini` declara o marcador `db` e `addopts = -m "not db"`;
    - `pytest` padrão continua com 7 testes verdes e ignora os testes `db`;
    - `pytest -m db` passa contra o Postgres do compose.

- [x] **T02 — feat(config): configurações da busca híbrida e da reordenação**
  - Atende: RF-05, RF-09, RNF-04 (D5).
  - Teste primeiro: `tests/test_config.py`:
    - padrões: `search_mode == "hybrid"` e `rerank_enabled is False`;
    - `rerank_active` é falso com `fake_llm=True` mesmo com `rerank_enabled=True`;
    - `collection_name` respeita `KB_COLLECTION`;
    - `SEARCH_MODE` inválido gera erro de validação.
  - Feito quando:
    - as variáveis da tabela §4 do plano existem em `config.py`, com `Literal` para o modo;
    - `.env.example` as documenta em pt-BR;
    - os testes estão verdes;
    - o retriever ainda não usa nada disso.

## Bloco B — Peças puras (sem banco)

- [x] **T03 [P] — test(contract): congela o JSON de TicketTriaged e Source**
  - Atende: RF-13, RNF-05 (CA-18).
  - Teste primeiro: `tests/test_contracts.py`. Serializa `TicketTriaged` com uma `Source` via `model_dump_json(by_alias=True)` e compara o conjunto **exato** de chaves e tipos com o esperado pelo `Events.java` (`ticketId, status, category, priority, sentiment, suggestedReply, confidence, sources[docId,title,snippet,score]`).
  - Feito quando: o teste está verde sem alterar `schemas.py`. É um teste de caracterização: não há implementação, e ele precisa passar de primeira e falhar se alguém mexer no contrato. Validar isso alterando um campo temporariamente.

- [x] **T04 [P] — feat(rag): fusão RRF determinística**
  - Atende: RF-03, RF-04, RNF-03.
  - Teste primeiro: `tests/test_fusion.py`:
    - CA-04: trecho repetido aparece uma vez e a lista respeita o limite;
    - CA-05: um trecho presente nos dois ramos vence um presente em só um;
    - CA-06: um ramo vazio faz a ordem ser igual à do outro;
    - empate resolvido por melhor rank e depois por `id`;
    - pesos alteram a ordem como esperado;
    - entrada idêntica sempre produz saída idêntica.
  - Feito quando: `app/rag/fusion.py::rrf_fuse(rankings, k, weights, limit)` é pura, tipada e sem I/O, e os testes estão verdes.

- [x] **T05 [P] — feat(rag): reordenação com tempo limite e degradação**
  - Atende: RF-05, RF-06, RNF-04.
  - Teste primeiro: `tests/test_rerank.py`, com rerankers falsos:
    - CA-07: desligado, a ordem não muda;
    - CA-08: ligado, a ordem segue os scores e fica restrita aos candidatos recebidos;
    - CA-09: um reranker que lança exceção ou que dorme além do timeout faz a ordem da fusão ser mantida, com `warning` registrado e status `error` ou `timeout` no trace;
    - `FastEmbedReranker` sem `fastembed` instalado degrada sem quebrar o import do módulo.
  - Feito quando:
    - `app/rag/rerank.py` tem `Reranker` (Protocol), `FastEmbedReranker` com import tardio e `apply_rerank(query, items, reranker, top_m, timeout_ms)`;
    - nada é importado de `fastembed` no carregamento do módulo;
    - os testes estão verdes.

- [x] **T06 [P] — feat(evals): métricas de recuperação**
  - Atende: RF-12.
  - Teste primeiro: `tests/test_metrics.py`:
    - `hit_at_k` com relevante na posição 1, na posição k, depois de k e ausente;
    - `reciprocal_rank` (1, 1/3, 0);
    - `dedupe_by_doc` mantém a primeira ocorrência;
    - `p95` por nearest-rank em listas de 1, 20 e 50 itens;
    - média de MRR.
  - Feito quando: `evals/metrics.py` é puro e os testes estão verdes.

## Bloco C — Banco e busca

- [x] **T07 — feat(rag): schema lexical idempotente (pt_unaccent, coluna gerada, GIN)**
  - Atende: RF-01, RF-10 (plano §2.1, §2.2, §3).
  - Teste primeiro: `tests/integration/test_schema_db.py` (`db`):
    - rodar `ensure_lexical_schema()` duas vezes não gera erro;
    - a coluna `document_tsv` e o índice `ix_embedding_document_tsv` existem;
    - linhas inseridas **antes** da migração ficam com `document_tsv` preenchido;
    - `to_tsvector('public.pt_unaccent','autenticação')` é igual ao de `'autenticacao'`.
  - Feito quando: `app/rag/schema.py` está implementado, o `PGVector.add_documents` continua funcionando com a coluna extra e `pytest` e `pytest -m db` estão verdes.

- [x] **T08 — feat(rag): busca lexical segura com filtros e similaridade**
  - Atende: RF-01, RF-08, RF-14, RNF-06 (plano §2.3, §2.4).
  - Teste primeiro: `tests/integration/test_lexical_db.py` (`db`), com documentos sintéticos numa coleção isolada:
    - CA-01: "erro 809" coloca o documento do 809 em 1º lugar;
    - CA-02: "não conecta" encontra o documento que contém "conectar";
    - CA-03: entradas como `'"!&|:* <-> ()'`, `"or and not"`, `"de a o"` e uma string vazia devolvem `[]` sem exceção;
    - texto com `'); DROP TABLE x; --` é tratado como texto;
    - CA-11 (ramo lexical): o filtro `{"customer_id": "A"}` exclui trechos com `"B"` e trechos sem o campo;
    - `similarity` é igual a `1 - cosine_distance` calculada pelo PGVector para o mesmo trecho.
  - Feito quando: `app/rag/lexical.py::lexical_search(...)` usa apenas parâmetros ligados (nenhuma f-string com dados do usuário) e as duas suítes estão verdes.

- [x] **T09 — fix(rag): reingestão poda trechos órfãos**
  - Atende: RF-10 (CA-13).
  - Teste primeiro: `tests/integration/test_ingest_db.py` (`db`):
    - um documento com 3 trechos reingerido com 1 trecho fica com 1 linha;
    - um termo que só existia na versão antiga não é encontrado nem pela busca vetorial nem pela lexical;
    - outros documentos e outras coleções ficam intactos;
    - *(correção do plano, R8)* o mesmo `doc_id` ingerido em duas coleções gera linhas independentes;
    - um trecho no formato antigo (`doc_id:i`) some depois da reingestão.
  - Feito quando:
    - `ingest_document` grava ids `{coleção}:{doc_id}:{i}`, faz upsert e depois apaga os ids antigos do mesmo `doc_id` na mesma coleção;
    - as suítes estão verdes.

- [x] **T10 — feat(rag): orquestração híbrida no retriever**
  - Atende: RF-02, RF-03, RF-04, RF-05, RF-07, RF-08, RF-09, RF-14, RNF-09.
  - Teste primeiro:
    - `tests/test_retriever.py` (unitário, com ramos e embeddings substituídos por stubs):
      - `build_filters` cobre CA-10 (`REDE_VPN` filtra; `OUTROS` e `None` não filtram; valor não-string gera `ValueError`);
      - o modo `vector` chama só o ramo vetorial, exatamente como hoje;
      - o modo `hybrid` embute a consulta uma vez, chama os dois ramos com o **mesmo** filtro, funde, aplica a reordenação só se `rerank_active` e corta em `top_k`;
      - falha no ramo lexical gera `warning` e o resultado vem só do vetorial;
      - o formato do dicionário de saída é idêntico ao de hoje.
    - `tests/integration/test_hybrid_db.py` (`db`):
      - CA-12: o modo `vector` dá o mesmo resultado da implementação atual;
      - CA-21: um trecho que veio só do lexical tem `score` igual à similaridade cosseno;
      - CA-22: o mesmo trecho tem o mesmo `score` nos dois modos;
      - CA-11 de ponta a ponta, com reranker falso ligado.
  - Feito quando:
    - existem `search()` e `search_with_trace()`;
    - `nodes.py` não foi alterado;
    - `test_flow.py` continua verde;
    - as duas suítes estão verdes.

- [x] **T11 — feat(rag): log estruturado por etapa sem texto do chamado**
  - Atende: RNF-07 (CA-20).
  - Teste primeiro: `tests/test_retriever.py::test_log_sem_texto`. Com `caplog`, a linha `retrieval mode=...` contém contagens, `rerank=` e os tempos `t_*`, e **não** contém nenhuma palavra da consulta nem os valores dos filtros.
  - Feito quando: há uma linha `INFO` por recuperação no logger `triagem.rag` e os testes estão verdes.

- [x] **T12 — feat(rag): CLI de reindexação e schema no startup**
  - Atende: RF-10 (CA-14).
  - Teste primeiro: `tests/integration/test_reindex_db.py` (`db`):
    - partindo de uma base criada **sem** a coluna (simulada com `DROP COLUMN`), `reindex.main([pasta])` deixa todos os trechos encontráveis pelos dois ramos;
    - a segunda execução não muda a contagem nem gera duplicatas;
    - a verificação imprime `document_tsv nulos: 0`.
    - Teste unitário: uma falha em `ensure_lexical_schema` no `lifespan` registra o erro sem impedir o startup (com stub).
  - Feito quando:
    - `python -m app.rag.reindex [pasta]` funciona e sai com código ≠ 0 em falha;
    - `ingest.py` e `main.py` chamam `ensure_lexical_schema()`;
    - as suítes estão verdes.

- [x] **T13 — build(ai-service): reranker local opcional (fastembed) e medição**
  - Atende: RF-05, RNF-01, RNF-02 (D2, D3; risco R2 do plano).
  - Teste primeiro: `tests/integration/test_rerank_model.py`, com um marcador próprio `rerank` (exige `fastembed` e o modelo baixado). Em português, o trecho relevante deve receber score maior que o irrelevante.
  - Feito quando:
    - existem `requirements-rerank.txt` e `ARG INSTALL_RERANK=false` no Dockerfile;
    - a imagem builda com e sem o argumento;
    - o tamanho das duas imagens e a memória RSS com o modelo carregado estão anotados (rascunho para o `results.md`);
    - foi feita uma **medição preliminar do p95**. *(Feita: o `bge-v2-m3-int8` ficou inviável, com 42,8 s e 11,9 s. Modelo trocado pela correção R2 aprovada.)*
    - o modelo padrão é o `mmarco-mMiniLMv2-L12` registrado como customizado, com `RERANK_CANDIDATES=10` e `RERANK_MAX_CHARS=512`; o teste em português passa com ele.

## Bloco D — Dados e avaliação

- [x] **T14 [P] — docs(kb): amplia a base de conhecimento de exemplo**
  - Atende: RF-11 (D4). Pode ser feita a qualquer momento depois da T01.
  - Teste primeiro: `tests/test_kb.py`:
    - entre 15 e 20 arquivos `.md`;
    - as 5 categorias (`REDE_VPN`, `ACESSO_SENHA`, `EMAIL`, `HARDWARE`, `SOFTWARE`) têm pelo menos 2 documentos cada;
    - todo arquivo começa com um título `# `;
    - os nomes de arquivo (que viram `doc_id`) são únicos;
    - nenhum documento tem PII real (verificado com `mask_pii(texto) == texto`).
  - Feito quando:
    - os 3 documentos atuais foram mantidos e há documentos fictícios novos com códigos de erro, siglas e nomes de sistemas;
    - existem pelo menos 3 pares de documentos parecidos, por exemplo "VPN não autentica" × "VPN lenta" e "Outlook não sincroniza" × "caixa do Outlook cheia";
    - o teste está verde.

- [x] **T15 — test(evals): conjunto de avaliação de recuperação**
  - Atende: RF-11 (CA-24). Depende da T14.
  - Teste primeiro: `tests/test_retrieval_dataset.py`:
    - entre 40 e 60 linhas JSON válidas;
    - `id` único;
    - todo `relevant_doc_ids` existe em `kb/`;
    - as 5 categorias são cobertas;
    - `kind` ∈ {`literal`, `paraphrase`}, com cada tipo entre 40% e 60% do total;
    - nenhuma consulta `paraphrase` contém o código ou a sigla característica do documento relevante (lista de termos-chave no próprio item, campo `key_terms`).
  - Feito quando: `evals/retrieval_dataset.jsonl` existe e o teste está verde.

- [x] **T16 — feat(evals): CLI de avaliação baseline × híbrida**
  - Atende: RF-12 (CA-15, CA-16).
  - Teste primeiro: `tests/test_run_retrieval_eval.py` (unitário, com `search_with_trace` substituído por stub):
    - gera a tabela com hit@1/3/5, MRR@5, latência média e p95 (total e sem embedding) para cada modo;
    - separa `literal` de `paraphrase`;
    - grava JSON com as mesmas métricas;
    - as consultas de aquecimento são excluídas da latência;
    - duas execuções com o mesmo stub geram JSON de qualidade idêntico.
  - Feito quando:
    - `python -m evals.run_retrieval_eval --modes vector,lexical,hybrid[,hybrid_rerank] --out ...` roda contra o Postgres do compose, usando uma coleção isolada `eval_*`;
    - o modo `hybrid_rerank` é pulado com aviso se o `fastembed` não estiver instalado;
    - o teste está verde.

## Bloco E — Fase 5 (verificação, depois de todas as tarefas acima)

- [x] **T17 — docs: README e .env.example**
  - Atende: RF-09, RF-10, RF-12, RF-14.
  - Feito quando o README cobre:
    - as novas variáveis;
    - a busca híbrida no diagrama do RAG;
    - como reindexar (`python -m app.rag.reindex kb`);
    - como rodar `pytest -m db` e a avaliação;
    - como ligar o reranker (`INSTALL_RERANK`, cache do modelo);
    - a semântica do `score` (D1);
    - o rollback (`SEARCH_MODE=vector`);
    - o SQL para DBA (`unaccent`).
  - A seção "Limitações conhecidas" deve estar atualizada.

- [ ] **T18 — docs(spec): resultados e rastreabilidade**
  - Atende: CA-15, CA-16, CA-17, CA-19, CA-23. Depende de T16 e T17.
  - Feito quando:
    - a avaliação foi rodada duas vezes no modo simulado, com qualidade idêntica (CA-16);
    - o `results.md` tem baseline × lexical × híbrida × híbrida+rerank, com latência e as medições da T13;
    - existe a tabela de rastreabilidade RF/RNF/CA → teste ou evidência;
    - o E2E com `docker compose up --build`, a reindexação e a triagem de um chamado foi registrado (CA-19);
    - o **CA-17 (v3) foi verificado**: no modo simulado, híbrida ≥ baseline e hit@5 ≥ 0,80; MRR ≥ 0,60 apenas se o modo real for executado. O p95 da reordenação está medido (se passar de 1,5 s, `RERANK_CANDIDATES=5`).

---

## Ordem sugerida

```
T01 → T02 → {T03, T04, T05, T06, T14} [P] → T07 → T08 → T09 → T10 → T11 → T12 → T13
     → T15 (depois da T14) → T16 → T17 → T18 → revisão do diff → PR
```
