"""Busca por termos (full-text em português) sobre os trechos da coleção atual.

Segurança (RNF-06): o texto do chamado entra SOMENTE como parâmetro ligado. O próprio Postgres o
converte em lexemas normalizados, cada lexema é escapado com quote_literal e unido por OU (|).
Operadores digitados pelo usuário (!, &, |, :*, <->, aspas) nunca viram lógica de consulta.

Acesso (spec 002, RF-16): o trecho só volta se alguma de suas `access_tags` estiver na lista permitida
(`?|`, parâmetro ligado). Trecho sem `access_tags` não satisfaz o predicado: invisível.
"""
import json
from dataclasses import dataclass

from sqlalchemy import text

from app.rag.schema import TSV_COLUMN, fts_regconfig
from app.rag.store import collection_id, sql_engine


@dataclass(frozen=True)
class LexicalHit:
    id: str
    content: str
    metadata: dict
    lex_score: float
    similarity: float  # 1 - distância cosseno, mesma fórmula do PGVector (RF-14)


_SQL = f"""
WITH q AS (
  SELECT NULLIF(string_agg(quote_literal(lexeme), ' | '), '')::tsquery AS tsq
  FROM unnest(to_tsvector(CAST(:cfg AS regconfig), :query))
)
SELECT e.id, e.document, e.cmetadata,
       ts_rank_cd(e.{TSV_COLUMN}, q.tsq, 1)          AS lex_score,
       1 - (e.embedding <=> CAST(:qvec AS vector))   AS similarity
FROM langchain_pg_embedding e, q
WHERE q.tsq IS NOT NULL
  AND e.collection_id = CAST(:collection_id AS uuid)
  AND e.cmetadata @> CAST(:filters AS jsonb)
  AND (e.cmetadata -> 'access_tags') ?| CAST(:access_tags AS text[])
  AND e.{TSV_COLUMN} @@ q.tsq
ORDER BY lex_score DESC, e.id ASC
LIMIT :limit
"""


def lexical_search(
    query: str, query_vector: list[float], filters: dict[str, str], limit: int, access_tags: list[str]
) -> list[LexicalHit]:
    if not access_tags or not all(isinstance(t, str) for t in access_tags):
        raise ValueError("access_tags deve ser uma lista não vazia de strings (spec 002)")
    if not query or not query.strip():
        return []
    for key, value in filters.items():
        if not isinstance(value, str):
            raise ValueError(f"filtro {key!r} deve ser string")

    with sql_engine().connect() as conn:
        cid = collection_id(conn)
        if cid is None:
            return []
        rows = conn.execute(
            text(_SQL),
            {
                "cfg": fts_regconfig(),
                "query": query,
                "qvec": "[" + ",".join(repr(float(x)) for x in query_vector) + "]",
                "collection_id": cid,
                "filters": json.dumps(filters),
                "access_tags": list(access_tags),
                "limit": limit,
            },
        ).all()
    return [
        LexicalHit(
            id=r.id,
            content=r.document,
            metadata=r.cmetadata or {},
            lex_score=float(r.lex_score),
            similarity=float(r.similarity),
        )
        for r in rows
    ]
