"""Ingestão da base de conhecimento.

Uso:  python -m app.rag.ingest kb      (pastas = categorias: kb/REDE_VPN/*.md)
"""
import sys
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import text

from app.config import settings
from app.rag.store import collection_id, sql_engine, vector_store

_splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)

_PRUNE = text(
    "DELETE FROM langchain_pg_embedding "
    "WHERE collection_id = CAST(:cid AS uuid) AND cmetadata->>'doc_id' = :doc_id "
    "AND NOT (id = ANY(:keep))"
)


def chunk_id(doc_id: str, index: int) -> str:
    return f"{settings.collection_name}:{doc_id}:{index}"


def ingest_document(doc_id: str, title: str, category: str, content: str) -> int:
    chunks = _splitter.split_text(content)
    docs = [
        Document(page_content=c, metadata={"doc_id": doc_id, "title": title, "category": category})
        for c in chunks
    ]
    # Ids estáveis (reingestão atualiza) e prefixados pela coleção: a PK do PGVector é global,
    # então o mesmo doc_id em outra coleção não pode colidir (plano R8).
    ids = [chunk_id(doc_id, i) for i in range(len(chunks))]
    store = vector_store()
    if docs:
        store.add_documents(docs, ids=ids)
    # Poda DEPOIS do upsert: trechos antigos que sobraram (documento encolheu) saem, e o documento
    # nunca fica ausente durante a reingestão (RF-10).
    with sql_engine().begin() as conn:
        cid = collection_id(conn)
        if cid is not None:
            conn.execute(_PRUNE, {"cid": cid, "doc_id": doc_id, "keep": ids})
    return len(chunks)


def ingest_folder(folder: str) -> int:
    from app.rag.schema import ensure_lexical_schema

    ensure_lexical_schema()
    total = 0
    for md in sorted(Path(folder).rglob("*.md")):
        text_ = md.read_text(encoding="utf-8")
        first = text_.splitlines()[0] if text_ else ""
        title = first.lstrip("# ").strip() or md.stem
        n = ingest_document(md.stem, title, md.parent.name.upper(), text_)
        print(f"{md}: {n} trechos")
        total += n
    return total


if __name__ == "__main__":
    print("total:", ingest_folder(sys.argv[1] if len(sys.argv) > 1 else "kb"))
