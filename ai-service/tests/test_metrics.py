import pytest

from evals.metrics import dedupe_by_doc, hit_at_k, mean, p95, reciprocal_rank

RELEVANT = {"alvo"}


@pytest.mark.parametrize(
    ("ranked", "k", "expected"),
    [
        (["alvo", "x", "y"], 1, 1.0),
        (["x", "y", "alvo"], 3, 1.0),  # exatamente na posição k
        (["x", "y", "alvo"], 2, 0.0),  # depois de k
        (["x", "y"], 5, 0.0),  # ausente
        ([], 5, 0.0),
    ],
)
def test_hit_at_k(ranked, k, expected):
    assert hit_at_k(ranked, RELEVANT, k) == expected


def test_hit_at_k_com_varios_relevantes():
    assert hit_at_k(["x", "b"], {"a", "b"}, 2) == 1.0


@pytest.mark.parametrize(
    ("ranked", "k", "expected"),
    [
        (["alvo", "x"], 5, 1.0),
        (["x", "y", "alvo"], 5, 1 / 3),
        (["x", "y", "alvo"], 2, 0.0),  # fora do corte k
        (["x"], 5, 0.0),
    ],
)
def test_reciprocal_rank(ranked, k, expected):
    assert reciprocal_rank(ranked, RELEVANT, k) == pytest.approx(expected)


def test_reciprocal_rank_usa_o_primeiro_relevante():
    assert reciprocal_rank(["x", "b", "a"], {"a", "b"}, 5) == pytest.approx(1 / 2)


def test_dedupe_mantem_primeira_ocorrencia():
    assert dedupe_by_doc(["a", "b", "a", "c", "b"]) == ["a", "b", "c"]


def test_mean():
    assert mean([1.0, 0.0, 0.5]) == pytest.approx(0.5)
    assert mean([]) == 0.0


def test_p95_nearest_rank():
    assert p95([7.0]) == 7.0
    assert p95([float(i) for i in range(1, 21)]) == 19.0  # ceil(0.95*20)=19 -> 19º valor
    assert p95([float(i) for i in range(1, 51)]) == 48.0  # ceil(47.5)=48
    assert p95([3.0, 1.0, 2.0]) == 3.0  # ordena antes
    assert p95([]) == 0.0
