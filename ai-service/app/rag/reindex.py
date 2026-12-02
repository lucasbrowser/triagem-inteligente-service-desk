"""Reindexação da base para a busca híbrida (idempotente).

Uso:  python -m app.rag.reindex [pasta]

1. Aplica o schema lexical (a coluna gerada preenche os trechos já existentes).
2. Se `pasta` for informada, reingere os documentos (ids no formato novo, poda de órfãos).
3. Verifica a coleção e imprime: total de trechos, document_tsv nulos (deve ser 0) e duplicatas.
"""
import sys

from sqlalchemy import text

from app.config import settings
from app.rag.ingest import ingest_folder
from app.rag.schema import TSV_COLUMN, ensure_lexical_schema
from app.rag.store import collection_id, sql_engine

_VERIFY = text(
    f"""
    SELECT count(*)                                                    AS total,
           count(*) FILTER (WHERE {TSV_COLUMN} IS NULL)                AS nulls,
           count(*) - count(DISTINCT (cmetadata->>'doc_id', document)) AS duplicates
    FROM langchain_pg_embedding WHERE collection_id = CAST(:cid AS uuid)
    """
)


def main(argv: list[str]) -> int:
    try:
        ensure_lexical_schema()
        if argv:
            ingest_folder(argv[0])
        with sql_engine().connect() as conn:
            cid = collection_id(conn)
            total, nulls, duplicates = conn.execute(_VERIFY, {"cid": cid}).one() if cid else (0, 0, 0)
    except Exception as exc:  # noqa: BLE001 - CLI: reporta e sai com erro
        print(f"reindexação falhou: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print(f"coleção: {settings.collection_name}")
    print(f"trechos: {total}")
    print(f"document_tsv nulos: {nulls}")
    print(f"duplicatas: {duplicates}")
    return 0 if nulls == 0 and duplicates == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
