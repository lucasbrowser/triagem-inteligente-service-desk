"""CLI de avaliação (RF-12, CA-15, CA-16) com buscas substituídas por stubs."""
import json

import pytest

from evals.run_retrieval_eval import Outcome, evaluate, format_table, write_json

ROWS = [
    {"id": "q1", "query": "a", "category": None, "relevant_doc_ids": ["d1"], "kind": "literal", "key_terms": ["a"]},
    {"id": "q2", "query": "b", "category": "EMAIL", "relevant_doc_ids": ["d2"], "kind": "paraphrase", "key_terms": ["x"]},
    {"id": "q3", "query": "c", "category": None, "relevant_doc_ids": ["d3"], "kind": "paraphrase", "key_terms": ["y"]},
    {"id": "q4", "query": "d", "category": None, "relevant_doc_ids": ["d4"], "kind": "literal", "key_terms": ["d"]},
]

# ranking devolvido por modo, por consulta (com trechos repetidos do mesmo documento)
RANKINGS = {
    "vector": {"a": ["d9", "d1"], "b": ["d9"], "c": ["d3"], "d": ["d8", "d8", "d7", "d6", "d5", "d4"]},
    "hybrid": {"a": ["d1", "d1"], "b": ["d9", "d2"], "c": ["d3"], "d": ["d4"]},
}


class Recorder:
    def __init__(self, mode):
        self.mode = mode
        self.calls = []

    def __call__(self, query, category):
        self.calls.append((query, category))
        return Outcome(doc_ids=RANKINGS[self.mode][query], total_ms=10.0, embed_ms=4.0)


def _report(warmup=2):
    fns = {m: Recorder(m) for m in RANKINGS}
    return evaluate(ROWS, fns, k=5, warmup=warmup), fns


def test_metricas_por_modo():
    report, _ = _report()
    v, h = report["modes"]["vector"]["quality"], report["modes"]["hybrid"]["quality"]
    # vector: q1 rank 2, q2 ausente, q3 rank 1, q4 rank 6 (dedupe: d8,d7,d6,d5,d4 -> rank 5)
    assert v["hit@1"] == pytest.approx(0.25)
    assert v["hit@3"] == pytest.approx(0.5)
    assert v["hit@5"] == pytest.approx(0.75)
    assert v["mrr@5"] == pytest.approx((1 / 2 + 0 + 1 + 1 / 5) / 4)
    assert h["hit@1"] == pytest.approx(0.75) and h["mrr@5"] == pytest.approx((1 + 0.5 + 1 + 1) / 4)


def test_separa_literal_e_parafrase():
    report, _ = _report()
    by_kind = report["modes"]["hybrid"]["by_kind"]
    assert by_kind["literal"]["n"] == 2 and by_kind["paraphrase"]["n"] == 2
    assert by_kind["literal"]["mrr@5"] == pytest.approx(1.0)
    assert by_kind["paraphrase"]["mrr@5"] == pytest.approx(0.75)


def test_latencia_total_e_sem_embedding_excluindo_aquecimento():
    report, fns = _report(warmup=2)
    lat = report["modes"]["vector"]["latency_ms"]
    assert lat["n"] == 4  # todas as consultas medidas; aquecimento roda antes, à parte
    assert lat["mean"] == 10.0 and lat["p95"] == 10.0
    assert lat["mean_excl_embed"] == 6.0 and lat["p95_excl_embed"] == 6.0
    assert len(fns["vector"].calls) == 4 + 2  # 2 chamadas extras de aquecimento


def test_categoria_do_dataset_e_repassada():
    _, fns = _report(warmup=0)
    assert fns["hybrid"].calls[1] == ("b", "EMAIL")


def test_ranks_por_consulta_para_diagnostico():
    report, _ = _report()
    assert report["modes"]["vector"]["per_query"] == {"q1": 2, "q2": None, "q3": 1, "q4": 5}


def test_tabela_legivel():
    report, _ = _report()
    table = format_table(report)
    for token in ("vector", "hybrid", "hit@1", "hit@3", "hit@5", "MRR@5", "p95", "literal", "paráfrase"):
        assert token in table


def test_json_e_qualidade_deterministica(tmp_path):
    out1, out2 = tmp_path / "r1.json", tmp_path / "r2.json"
    write_json(_report()[0], out1)
    write_json(_report()[0], out2)
    r1, r2 = json.loads(out1.read_text(encoding="utf-8")), json.loads(out2.read_text(encoding="utf-8"))
    for mode in RANKINGS:
        assert r1["modes"][mode]["quality"] == r2["modes"][mode]["quality"]
        assert r1["modes"][mode]["per_query"] == r2["modes"][mode]["per_query"]


# ---------------------------------------------------------------- spec 002: escopo e vazamentos (CA-29, R9)
from evals.run_retrieval_eval import forbidden_doc_ids, scope_tags  # noqa: E402


def test_vazamentos_contados_por_modo():
    fns = {m: Recorder(m) for m in RANKINGS}
    report = evaluate(ROWS, fns, k=5, warmup=0, forbidden={"d9"})
    assert report["modes"]["vector"]["leaks"] == 2  # "a" e "b" devolvem d9
    assert report["modes"]["hybrid"]["leaks"] == 1  # só "b"
    assert report["meta"]["forbidden_docs"] == 1


def test_sem_documentos_proibidos_nao_ha_vazamento():
    report, _ = _report()
    assert all(r["leaks"] == 0 for r in report["modes"].values())


def test_escopos():
    assert scope_tags("cliente") == ["public"]
    staff = scope_tags("staff")
    assert {"public", "internal", "team:infraestrutura", "team:aplicacoes", "team:acessos"} == set(staff)
    with pytest.raises(ValueError):
        scope_tags("admin")


def test_documentos_proibidos_vem_da_visibilidade_declarada(tmp_path):
    (tmp_path / "EMAIL").mkdir()
    docs = {
        "pub": "---\nvisibility: PUBLICO\n---\n# A",
        "int": "---\nvisibility: INTERNO\n---\n# B",
        "eq": "---\nvisibility: EQUIPE\nteams: acessos\n---\n# C",
    }
    for name, content in docs.items():
        (tmp_path / "EMAIL" / f"{name}.md").write_text(content, encoding="utf-8")
    assert forbidden_doc_ids(str(tmp_path), ["public"]) == {"int", "eq"}
    assert forbidden_doc_ids(str(tmp_path), ["internal", "public"]) == {"eq"}
    assert forbidden_doc_ids(str(tmp_path), scope_tags("staff")) == set()


def test_tabela_mostra_vazamentos():
    fns = {m: Recorder(m) for m in RANKINGS}
    table = format_table(evaluate(ROWS, fns, k=5, warmup=0, forbidden={"d9"}))
    assert "vazamentos" in table
