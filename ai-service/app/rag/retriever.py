"""Recuperação de trechos da base de conhecimento (spec 001).

- SEARCH_MODE=vector: busca só por significado (comportamento anterior, rollback).
- SEARCH_MODE=hybrid: significado + termos (full-text pt), fusão RRF e reordenação local opcional.

Em qualquer modo, cada item devolvido tem o mesmo formato de antes:
{doc_id, title, snippet, content, score}, onde `score` é a similaridade por significado entre a
consulta e o trecho (D1/RF-14) — a ORDEM da lista vem da fusão/reordenação, não do score.

Acesso (spec 002, RF-16/RF-19): `access_tags` é OBRIGATÓRIO e vira filtro de metadados NA CONSULTA,
nos dois ramos, antes da fusão e da reordenação. Um trecho só volta se alguma de suas `access_tags`
estiver na lista permitida; trechos sem `access_tags` (base anterior à 002) nunca voltam.
"""
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Literal

from app.auth.access import scope_of
from app.config import settings
from app.rag.fusion import rrf_fuse
from app.rag.lexical import lexical_search
from app.rag.rerank import Reranker, apply_rerank, get_reranker
from app.rag.store import embeddings, vector_store

log = logging.getLogger("triagem.rag")

SNIPPET_CHARS = 300
ACCESS_FIELD = "access_tags"
_ACCESS_TAG = re.compile(r"public|internal|team:[a-z0-9][a-z0-9_-]{0,39}")


@dataclass
class Trace:
    mode: str
    filter_keys: list[str]
    vector: int = 0
    lexical: int = 0
    fused: int = 0
    returned: int = 0
    lexical_status: Literal["ok", "error", "skipped"] = "skipped"
    rerank: str = "off"
    scope: str = "public"
    access_tag_count: int = 0
    timings_ms: dict[str, float] = field(default_factory=dict)


def build_filters(category: str | None, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Filtro único aplicado a todos os ramos (RF-07/RF-08). OUTROS/None = sem filtro de categoria."""
    flt: dict[str, str] = {}
    if category and category != "OUTROS":
        flt["category"] = category
    for key, value in (extra or {}).items():
        if key == ACCESS_FIELD:
            raise ValueError("o acesso só entra por access_tags (spec 002, plano §2.6)")
        if not isinstance(value, str):
            raise ValueError(f"filtro {key!r} deve ser string, recebido {type(value).__name__}")
        flt[key] = value
    return flt


def normalize_access_tags(tags: object) -> list[str]:
    """Valida e normaliza as tags permitidas. Vazio/ausente/formato desconhecido -> erro (nunca "tudo")."""
    if not isinstance(tags, (list, tuple)) or not tags:
        raise ValueError("access_tags deve ser uma lista não vazia (spec 002, RF-16)")
    for tag in tags:
        if not isinstance(tag, str) or not _ACCESS_TAG.fullmatch(tag):
            raise ValueError(f"tag de acesso inválida: {tag!r}")
    return sorted(set(tags))


def vector_filter(flt: dict[str, str], access_tags: list[str]) -> dict:
    """Filtro do PGVector: igualdades AND (alguma access_tag do trecho está na lista permitida).

    `$eq` sobre um array usa o modo lax do jsonpath, que desembrulha o array (plano §2.6).
    """
    clauses: list[dict] = [{key: {"$eq": value}} for key, value in sorted(flt.items())]
    clauses.append({"$or": [{ACCESS_FIELD: {"$eq": tag}} for tag in access_tags]})
    return {"$and": clauses}


def _item(content: str, metadata: dict, similarity: float) -> dict:
    return {
        "doc_id": metadata.get("doc_id", ""),
        "title": metadata.get("title", ""),
        "snippet": content[:SNIPPET_CHARS],
        "content": content,
        "score": round(float(similarity), 4),
    }


def search(
    query: str,
    category: str | None = None,
    k: int | None = None,
    filters: dict[str, str] | None = None,
    *,
    access_tags: list[str],
) -> list[dict]:
    return search_with_trace(query, category=category, k=k, filters=filters, access_tags=access_tags)[0]


def search_with_trace(
    query: str,
    category: str | None = None,
    k: int | None = None,
    filters: dict[str, str] | None = None,
    *,
    access_tags: list[str],
    mode: Literal["vector", "hybrid"] | None = None,
    reranker: Reranker | None = None,
    rerank: bool | None = None,
) -> tuple[list[dict], Trace]:
    """`mode`, `reranker` e `rerank` sobrepõem a configuração (usados pela avaliação)."""
    start = time.perf_counter()
    k = k or settings.top_k
    mode = mode or settings.search_mode
    tags = normalize_access_tags(access_tags)  # antes de qualquer consulta
    flt = build_filters(category, filters)
    trace = Trace(mode=mode, filter_keys=sorted(flt), scope=scope_of(tags), access_tag_count=len(tags))

    if mode == "vector":
        results = _vector_only(query, k, flt, tags, trace)
    else:
        results = _hybrid(query, k, flt, tags, trace, reranker, rerank)

    trace.returned = len(results)
    trace.timings_ms["total"] = _ms(start)
    _log(trace)
    return results, trace


def _log(trace: Trace) -> None:
    """Uma linha por recuperação: nomes dos filtros, contagens e tempos — nunca texto ou valores.

    Do acesso, só o escopo (public|staff) e a quantidade de tags: nunca nomes de equipe (spec 002).
    """
    timings = " ".join(f"t_{name}={value}ms" for name, value in trace.timings_ms.items())
    log.info(
        "retrieval mode=%s filters=[%s] scope=%s access_tags=%d vector=%d lexical=%d lexical_status=%s "
        "fused=%d rerank=%s returned=%d %s",
        trace.mode,
        ",".join(trace.filter_keys),
        trace.scope,
        trace.access_tag_count,
        trace.vector,
        trace.lexical,
        trace.lexical_status,
        trace.fused,
        trace.rerank,
        trace.returned,
        timings,
    )


# ------------------------------------------------------------------ modos
def _vector_only(query: str, k: int, flt: dict[str, str], tags: list[str], trace: Trace) -> list[dict]:
    """Comportamento anterior à spec 001 (CA-12), agora sempre com o filtro de acesso (spec 002)."""
    t = time.perf_counter()
    results = vector_store().similarity_search_with_score(query, k=k, filter=vector_filter(flt, tags))
    trace.timings_ms["vector"] = _ms(t)
    trace.vector = len(results)
    # distância cosseno -> similaridade
    return [_item(d.page_content, d.metadata, 1 - float(dist)) for d, dist in results]


def _hybrid(
    query: str,
    k: int,
    flt: dict[str, str],
    tags: list[str],
    trace: Trace,
    reranker: Reranker | None,
    rerank: bool | None,
) -> list[dict]:
    n = settings.retrieval_candidates

    t = time.perf_counter()
    qvec = embeddings().embed_query(query)
    trace.timings_ms["embed"] = _ms(t)

    items: dict[str, dict] = {}

    t = time.perf_counter()
    vec = vector_store().similarity_search_with_score_by_vector(qvec, k=n, filter=vector_filter(flt, tags))
    trace.timings_ms["vector"] = _ms(t)
    trace.vector = len(vec)
    vector_ids = []
    for d, dist in vec:
        items.setdefault(d.id, _item(d.page_content, d.metadata, 1 - float(dist)))
        vector_ids.append(d.id)

    t = time.perf_counter()
    lexical_ids = []
    try:
        hits = lexical_search(query, qvec, flt, n, tags)
        trace.lexical_status = "ok"
    except Exception as exc:  # noqa: BLE001 - lexical indisponível não derruba a triagem
        log.warning("busca lexical falhou (%s); usando só a busca vetorial", type(exc).__name__)
        hits = []
        trace.lexical_status = "error"
    trace.timings_ms["lexical"] = _ms(t)
    trace.lexical = len(hits)
    for h in hits:
        items.setdefault(h.id, _item(h.content, h.metadata, h.similarity))
        lexical_ids.append(h.id)

    t = time.perf_counter()
    fused = rrf_fuse(
        {"vector": vector_ids, "lexical": lexical_ids},
        k=settings.rrf_k,
        weights={"vector": settings.hybrid_vector_weight, "lexical": settings.hybrid_lexical_weight},
        limit=len(items),
    )
    ordered = [items[f.id] for f in fused]
    trace.timings_ms["fuse"] = _ms(t)
    trace.fused = len(ordered)

    enabled = settings.rerank_active if rerank is None else rerank
    if enabled and reranker is None:
        reranker = get_reranker(settings.rerank_model)
    t = time.perf_counter()
    ordered, trace.rerank = apply_rerank(
        query,
        ordered,
        reranker,
        enabled=enabled,
        top_m=settings.rerank_candidates,
        max_chars=settings.rerank_max_chars,
        timeout_ms=settings.rerank_timeout_ms,
    )
    trace.timings_ms["rerank"] = _ms(t)

    return ordered[:k]


def _ms(since: float) -> float:
    return round((time.perf_counter() - since) * 1000, 2)
