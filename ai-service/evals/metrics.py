"""Métricas de recuperação (funções puras). Ranks são base 1; listas já ordenadas por relevância."""
import math
from collections.abc import Collection, Iterable, Sequence


def dedupe_by_doc(doc_ids: Iterable[str]) -> list[str]:
    """Vários trechos do mesmo documento contam como um só, na posição do primeiro."""
    seen: set[str] = set()
    out: list[str] = []
    for d in doc_ids:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


def hit_at_k(ranked: Sequence[str], relevant: Collection[str], k: int) -> float:
    return 1.0 if any(d in relevant for d in ranked[:k]) else 0.0


def reciprocal_rank(ranked: Sequence[str], relevant: Collection[str], k: int) -> float:
    for position, d in enumerate(ranked[:k], start=1):
        if d in relevant:
            return 1.0 / position
    return 0.0


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def p95(values: Sequence[float]) -> float:
    """Percentil 95 por nearest-rank."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]
