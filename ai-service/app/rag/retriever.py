from app.config import settings
from app.rag.store import vector_store


def search(query: str, category: str | None = None, k: int | None = None) -> list[dict]:
    """Busca vetorial com filtro por categoria.

    TODO: busca híbrida (BM25/tsvector + vetor) e reranking; filtro por permissão/cliente.
    """
    flt = {"category": category} if category and category != "OUTROS" else None
    results = vector_store().similarity_search_with_score(query, k=k or settings.top_k, filter=flt)
    return [
        {
            "doc_id": d.metadata.get("doc_id", ""),
            "title": d.metadata.get("title", ""),
            "snippet": d.page_content[:300],
            "content": d.page_content,
            "score": round(1 - float(dist), 4),  # distância cosseno -> similaridade
        }
        for d, dist in results
    ]
