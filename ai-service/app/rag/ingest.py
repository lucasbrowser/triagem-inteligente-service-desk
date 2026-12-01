"""Ingestão da base de conhecimento.

Uso:  python -m app.rag.ingest kb      (pastas = categorias: kb/REDE_VPN/*.md)
"""
import sys
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.rag.store import vector_store

_splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)


def ingest_document(doc_id: str, title: str, category: str, content: str) -> int:
    chunks = _splitter.split_text(content)
    docs = [
        Document(page_content=c, metadata={"doc_id": doc_id, "title": title, "category": category})
        for c in chunks
    ]
    ids = [f"{doc_id}:{i}" for i in range(len(chunks))]  # ids estáveis -> reingestão atualiza
    vector_store().add_documents(docs, ids=ids)
    return len(chunks)


def ingest_folder(folder: str) -> int:
    total = 0
    for md in sorted(Path(folder).rglob("*.md")):
        text = md.read_text(encoding="utf-8")
        first = text.splitlines()[0] if text else ""
        title = first.lstrip("# ").strip() or md.stem
        n = ingest_document(md.stem, title, md.parent.name.upper(), text)
        print(f"{md}: {n} trechos")
        total += n
    return total


if __name__ == "__main__":
    print("total:", ingest_folder(sys.argv[1] if len(sys.argv) > 1 else "kb"))
