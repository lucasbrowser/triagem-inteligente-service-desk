"""Reciprocal Rank Fusion (RRF) determinística.

score(d) = soma, para cada ramo r em que d aparece, de  peso_r / (k + rank_r(d))   (rank base 1)

Desempate estável: maior score -> menor rank no melhor ramo -> id ascendente.
"""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Fused:
    id: str
    score: float
    best_rank: int
    ranks: dict[str, int] = field(default_factory=dict)


def rrf_fuse(
    rankings: Mapping[str, Sequence[str]],
    *,
    k: int,
    limit: int,
    weights: Mapping[str, float] | None = None,
) -> list[Fused]:
    scores: dict[str, float] = {}
    ranks: dict[str, dict[str, int]] = {}
    for branch, ids in rankings.items():
        weight = 1.0 if weights is None else weights.get(branch, 1.0)
        for rank, item_id in enumerate(ids, start=1):
            if branch in ranks.setdefault(item_id, {}):
                continue  # id repetido dentro do mesmo ramo: vale a melhor posição
            ranks[item_id][branch] = rank
            scores[item_id] = scores.get(item_id, 0.0) + weight / (k + rank)

    fused = [
        Fused(id=i, score=scores[i], best_rank=min(ranks[i].values()), ranks=dict(ranks[i]))
        for i in scores
    ]
    # round(): somas de ponto flutuante em ordens diferentes não podem desfazer um empate real.
    fused.sort(key=lambda f: (-round(f.score, 12), f.best_rank, f.id))
    return fused[:limit]
