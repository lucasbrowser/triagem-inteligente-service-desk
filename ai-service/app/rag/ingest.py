"""Ingestão da base de conhecimento.

Uso:  python -m app.rag.ingest kb      (pastas = categorias: kb/REDE_VPN/*.md)

Cada documento declara a visibilidade num front matter na 1ª linha (spec 002, RF-14):
    ---
    visibility: PUBLICO | INTERNO | EQUIPE
    teams: infraestrutura, acessos      # só para EQUIPE
    ---
Documentos sem declaração válida são rejeitados; numa pasta, tudo é validado ANTES de indexar.
"""
import sys
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import text

from app.config import settings
from app.rag.store import collection_id, sql_engine, vector_store
from app.rag.visibility import Visibility, parse_document

_splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)

_PRUNE = text(
    "DELETE FROM langchain_pg_embedding "
    "WHERE collection_id = CAST(:cid AS uuid) AND cmetadata->>'doc_id' = :doc_id "
    "AND NOT (id = ANY(:keep))"
)


def chunk_id(doc_id: str, index: int) -> str:
    return f"{settings.collection_name}:{doc_id}:{index}"


def ingest_document(doc_id: str, title: str, category: str, content: str, visibility: Visibility) -> int:
    if not isinstance(visibility, Visibility):
        raise TypeError("visibility deve ser um Visibility validado (spec 002, RF-14)")
    chunks = _splitter.split_text(content)
    base = {"doc_id": doc_id, "title": title, "category": category, **visibility.metadata()}
    docs = [Document(page_content=c, metadata=dict(base)) for c in chunks]
    # Ids estáveis (reingestão atualiza) e prefixados pela coleção: a PK do PGVector é global,
    # então o mesmo doc_id em outra coleção não pode colidir (plano 001, R8).
    ids = [chunk_id(doc_id, i) for i in range(len(chunks))]
    store = vector_store()
    if docs:
        store.add_documents(docs, ids=ids)
    # Poda DEPOIS do upsert: trechos antigos que sobraram (documento encolheu) saem, e o documento
    # nunca fica ausente durante a reingestão (spec 001, RF-10).
    with sql_engine().begin() as conn:
        cid = collection_id(conn)
        if cid is not None:
            conn.execute(_PRUNE, {"cid": cid, "doc_id": doc_id, "keep": ids})
    return len(chunks)


def _load(md: Path) -> tuple[str, str, str, str, Visibility]:
    try:
        vis, body = parse_document(md.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"{md}: {exc}") from None
    first = body.lstrip("\n").splitlines()[0] if body.strip() else ""
    title = first.lstrip("# ").strip() or md.stem
    return md.stem, title, md.parent.name.upper(), body, vis


def ingest_folder(folder: str) -> int:
    from app.rag.schema import ensure_lexical_schema

    ensure_lexical_schema()
    # Valida todos os documentos antes de indexar qualquer um (CA-14).
    docs = [_load(md) for md in sorted(Path(folder).rglob("*.md"))]
    total = 0
    for doc_id, title, category, body, vis in docs:
        n = ingest_document(doc_id, title, category, body, vis)
        print(f"{doc_id} [{vis.level}]: {n} trechos")
        total += n
    return total


if __name__ == "__main__":
    print("total:", ingest_folder(sys.argv[1] if len(sys.argv) > 1 else "kb"))
