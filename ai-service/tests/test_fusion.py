from app.rag.fusion import rrf_fuse


def _ids(fused):
    return [f.id for f in fused]


def test_trecho_repetido_aparece_uma_vez_e_respeita_limite():  # CA-04
    fused = rrf_fuse({"vector": ["a", "b", "c"], "lexical": ["b", "a", "d"]}, k=60, limit=3)
    assert len(fused) == 3
    assert len(set(_ids(fused))) == 3


def test_presente_nos_dois_ramos_vence_presente_em_um():  # CA-05
    fused = rrf_fuse({"vector": ["x", "both"], "lexical": ["y", "both"]}, k=60, limit=10)
    assert _ids(fused)[0] == "both"


def test_ramo_vazio_mantem_ordem_do_outro():  # CA-06
    assert _ids(rrf_fuse({"vector": [], "lexical": ["c", "a", "b"]}, k=60, limit=10)) == ["c", "a", "b"]
    assert _ids(rrf_fuse({"vector": ["c", "a", "b"], "lexical": []}, k=60, limit=10)) == ["c", "a", "b"]


def test_tudo_vazio():
    assert rrf_fuse({"vector": [], "lexical": []}, k=60, limit=5) == []


def test_empate_por_melhor_rank_e_depois_por_id():
    # "a" e "b" têm o mesmo score (rank 1 em ramos diferentes, mesmo peso): desempata por id.
    assert _ids(rrf_fuse({"vector": ["b"], "lexical": ["a"]}, k=60, limit=10)) == ["a", "b"]
    # "m" (ranks 1 e 2) e "n" (ranks 2 e 1): mesmo score e mesmo melhor rank (1) -> id.
    fused = rrf_fuse({"v": ["m", "n"], "l": ["n", "m"]}, k=60, limit=10)
    assert _ids(fused) == ["m", "n"]


def test_melhor_rank_desempata_antes_do_id():
    # k=0: "a" rank 2 em v (peso 2) -> 2/2 = 1.0; "z" rank 1 em l (peso 1) -> 1/1 = 1.0.
    fused = rrf_fuse({"v": ["q", "a"], "l": ["z"]}, k=0, weights={"v": 2.0, "l": 1.0}, limit=10)
    assert _ids(fused)[1:] == ["z", "a"]  # mesmo score 1.0; "z" tem melhor rank (1 < 2)


def test_pesos_alteram_a_ordem():
    rankings = {"vector": ["v1", "l1"], "lexical": ["l1", "v1"]}
    assert _ids(rrf_fuse(rankings, k=60, weights={"vector": 1.0, "lexical": 1.0}, limit=2)) == ["l1", "v1"]
    assert _ids(rrf_fuse(rankings, k=60, weights={"vector": 3.0, "lexical": 1.0}, limit=2))[0] == "v1"


def test_deterministico():
    rankings = {"vector": ["a", "b", "c", "d"], "lexical": ["d", "c", "e"]}
    runs = {tuple((f.id, f.score) for f in rrf_fuse(rankings, k=60, limit=4)) for _ in range(20)}
    assert len(runs) == 1


def test_score_e_ranks_expostos():
    fused = rrf_fuse({"vector": ["a"], "lexical": ["b", "a"]}, k=60, limit=10)
    a = next(f for f in fused if f.id == "a")
    assert a.ranks == {"vector": 1, "lexical": 2}
    assert abs(a.score - (1 / 61 + 1 / 62)) < 1e-12
