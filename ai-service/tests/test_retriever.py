"""Orquestração da recuperação com ramos substituídos (sem banco, sem rede)."""
import logging

import pytest
from langchain_core.documents import Document

from app.config import settings
from app.rag import retriever
from app.rag.lexical import LexicalHit

QUERY = "VPN com erro 809"
OUTPUT_KEYS = {"doc_id", "title", "snippet", "content", "score"}
TAGS = ["public"]


def vf(eq: dict, tags=("public",)) -> dict:
    """Filtro vetorial esperado: igualdades + "casa alguma tag de acesso" (spec 002, plano §2.6)."""
    clauses = [{k: {"$eq": v}} for k, v in sorted(eq.items())]
    clauses.append({"$or": [{"access_tags": {"$eq": t}} for t in tags]})
    return {"$and": clauses}


def _doc(chunk_id, doc_id, content="conteúdo"):
    return Document(id=chunk_id, page_content=content, metadata={"doc_id": doc_id, "title": doc_id.upper()})


class FakeVectorStore:
    def __init__(self, results):
        self.results = results  # [(Document, distance)]
        self.calls = []

    def similarity_search_with_score(self, query, k, filter=None):
        self.calls.append(("text", query, k, filter))
        return self.results[:k]

    def similarity_search_with_score_by_vector(self, embedding, k, filter=None):
        self.calls.append(("vector", tuple(embedding), k, filter))
        return self.results[:k]


class FakeEmbeddings:
    def __init__(self):
        self.calls = 0

    def embed_query(self, text):
        self.calls += 1
        return [0.1, 0.2]


@pytest.fixture
def env(monkeypatch):
    vs = FakeVectorStore([(_doc("c:a:0", "a", "texto a"), 0.2), (_doc("c:b:0", "b", "texto b"), 0.3)])
    emb = FakeEmbeddings()
    lex_calls = []
    lex_results = [
        LexicalHit(id="c:z:0", content="texto z", metadata={"doc_id": "z", "title": "Z"}, lex_score=0.9, similarity=0.11111),
        LexicalHit(id="c:b:0", content="texto b", metadata={"doc_id": "b", "title": "B"}, lex_score=0.5, similarity=0.7),
    ]

    def fake_lexical(query, qvec, filters, limit, access_tags):
        lex_calls.append((query, tuple(qvec), dict(filters), limit, list(access_tags)))
        return lex_results[:limit]

    monkeypatch.setattr(retriever, "vector_store", lambda: vs)
    monkeypatch.setattr(retriever, "embeddings", lambda: emb)
    monkeypatch.setattr(retriever, "lexical_search", fake_lexical)
    monkeypatch.setattr(settings, "fake_llm", True)
    monkeypatch.setattr(settings, "rerank_enabled", False)
    monkeypatch.setattr(settings, "top_k", 5)
    monkeypatch.setattr(settings, "retrieval_candidates", 20)

    class Env:
        pass

    e = Env()
    e.vs, e.emb, e.lex_calls, e.lex_results = vs, emb, lex_calls, lex_results
    return e


# ---------------------------------------------------------------- filtros (CA-10, RF-08)
def test_build_filters():
    assert retriever.build_filters("REDE_VPN") == {"category": "REDE_VPN"}
    assert retriever.build_filters("OUTROS") == {}
    assert retriever.build_filters(None) == {}
    assert retriever.build_filters("EMAIL", {"customer_id": "A"}) == {"category": "EMAIL", "customer_id": "A"}
    assert retriever.build_filters(None, {"team": "N1"}) == {"team": "N1"}


def test_build_filters_rejeita_valor_nao_string():
    with pytest.raises(ValueError):
        retriever.build_filters(None, {"customer_id": 123})


# ---------------------------------------------------------------- modo vector (RF-02, CA-12)
def test_modo_vector_e_o_comportamento_anterior(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "vector")
    out = retriever.search(QUERY, access_tags=TAGS, category="REDE_VPN")
    assert env.vs.calls == [("text", QUERY, 5, vf({"category": "REDE_VPN"}))]
    assert env.lex_calls == [] and env.emb.calls == 0
    assert [d["doc_id"] for d in out] == ["a", "b"]
    assert out[0] == {"doc_id": "a", "title": "A", "snippet": "texto a", "content": "texto a", "score": 0.8}


def test_modo_vector_sem_categoria_nao_filtra(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "vector")
    retriever.search(QUERY, access_tags=TAGS, category="OUTROS")
    assert env.vs.calls[0][3] == vf({})  # sem categoria, mas SEMPRE com o filtro de acesso


# ---------------------------------------------------------------- modo hybrid
def test_hibrido_embute_uma_vez_e_usa_mesmo_filtro_nos_dois_ramos(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    retriever.search(QUERY, access_tags=TAGS, category="REDE_VPN", filters={"customer_id": "A"})
    expected = {"category": "REDE_VPN", "customer_id": "A"}
    assert env.emb.calls == 1
    assert env.vs.calls == [("vector", (0.1, 0.2), 20, vf(expected))]
    assert env.lex_calls == [(QUERY, (0.1, 0.2), expected, 20, TAGS)]


def test_hibrido_funde_e_corta_em_top_k(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    monkeypatch.setattr(settings, "top_k", 2)
    out = retriever.search(QUERY, access_tags=TAGS)
    # "b" aparece nos dois ramos -> 1º; depois "a" (rank 1 vetorial) e "z" (rank 1 lexical) empatam: id
    assert [d["doc_id"] for d in out] == ["b", "a"]
    assert all(set(d) == OUTPUT_KEYS for d in out)


def test_hibrido_score_e_similaridade_mesmo_para_trecho_so_lexical(env, monkeypatch):  # RF-14, CA-21
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    out = {d["doc_id"]: d["score"] for d in retriever.search(QUERY, access_tags=TAGS)}
    assert out["z"] == 0.1111  # similaridade do trecho, não valor de ranking
    assert out["a"] == 0.8 and out["b"] == 0.7


def test_hibrido_snippet_limitado(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    env.lex_results[0] = LexicalHit(id="c:z:0", content="x" * 500, metadata={"doc_id": "z", "title": "Z"},
                                    lex_score=1.0, similarity=0.1)
    z = next(d for d in retriever.search(QUERY, access_tags=TAGS) if d["doc_id"] == "z")
    assert z["snippet"] == "x" * 300 and z["content"] == "x" * 500


def test_ramo_lexical_falhando_usa_so_vetorial(env, monkeypatch, caplog):  # RF-04
    monkeypatch.setattr(settings, "search_mode", "hybrid")

    def boom(*a, **k):
        raise RuntimeError("coluna document_tsv não existe")

    monkeypatch.setattr(retriever, "lexical_search", boom)
    with caplog.at_level(logging.WARNING, logger="triagem.rag"):
        out, trace = retriever.search_with_trace(QUERY, access_tags=TAGS)
    assert [d["doc_id"] for d in out] == ["a", "b"]
    assert trace.lexical_status == "error"
    assert "busca lexical falhou" in caplog.text and "809" not in caplog.text


def test_ramo_vetorial_vazio_usa_so_lexical(env, monkeypatch):  # CA-06 no retriever
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    env.vs.results = []
    assert [d["doc_id"] for d in retriever.search(QUERY, access_tags=TAGS)] == ["z", "b"]


# ---------------------------------------------------------------- reordenação
class PreferZ:
    def score(self, query, texts):
        return [1.0 if t == "texto z" else 0.0 for t in texts]


def test_reordenacao_so_quando_ativa(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    monkeypatch.setattr(retriever, "get_reranker", lambda name: PreferZ())

    monkeypatch.setattr(settings, "rerank_enabled", True)  # mas FAKE_LLM=true -> inativa (RNF-04)
    out, trace = retriever.search_with_trace(QUERY, access_tags=TAGS)
    assert out[0]["doc_id"] == "b" and trace.rerank == "off"

    monkeypatch.setattr(settings, "fake_llm", False)
    out, trace = retriever.search_with_trace(QUERY, access_tags=TAGS)
    assert out[0]["doc_id"] == "z" and trace.rerank == "ok"


def test_reordenacao_explicita_para_avaliacao(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    out, trace = retriever.search_with_trace(QUERY, access_tags=TAGS, reranker=PreferZ(), rerank=True)
    assert out[0]["doc_id"] == "z" and trace.rerank == "ok"


def test_modo_explicito_sobrepoe_configuracao(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    _, trace = retriever.search_with_trace(QUERY, access_tags=TAGS, mode="vector")
    assert trace.mode == "vector" and env.lex_calls == []


# ---------------------------------------------------------------- trace
def test_trace_tem_contagens_e_tempos(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    _, trace = retriever.search_with_trace(QUERY, access_tags=TAGS, category="REDE_VPN")
    assert (trace.vector, trace.lexical, trace.fused, trace.returned) == (2, 2, 3, 3)
    assert trace.filter_keys == ["category"]
    assert set(trace.timings_ms) >= {"embed", "vector", "lexical", "fuse", "rerank", "total"}
    assert all(v >= 0 for v in trace.timings_ms.values())


# ---------------------------------------------------------------- log (RNF-07, CA-20)
@pytest.mark.parametrize("mode", ["vector", "hybrid"])
def test_log_sem_texto(env, monkeypatch, caplog, mode):
    monkeypatch.setattr(settings, "search_mode", mode)
    # tokens com letras: números puros poderiam coincidir com tempos (t_total=0.809)
    query = "VPN do Jõao com falha E809X no notebook-xyz"
    with caplog.at_level(logging.INFO, logger="triagem.rag"):
        retriever.search(query, access_tags=TAGS, category="REDE_VPN", filters={"customer_id": "cliente-secreto"})
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("retrieval ")]
    assert len(lines) == 1
    line = lines[0]
    assert f"mode={mode}" in line
    assert "filters=[category,customer_id]" in line
    for field_ in ("vector=", "lexical=", "fused=", "rerank=", "returned=", "t_total="):
        assert field_ in line
    for word in query.split() + ["REDE_VPN", "cliente-secreto"]:
        assert word not in line, word


# ---------------------------------------------------------------- acesso (spec 002: RF-16, RF-19, plano §2.6)
STAFF = ["internal", "public", "team:infraestrutura"]


def test_access_tags_e_obrigatorio(env):
    with pytest.raises(TypeError):
        retriever.search(QUERY)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        retriever.search_with_trace(QUERY)  # type: ignore[call-arg]
    assert env.vs.calls == [] and env.lex_calls == []


@pytest.mark.parametrize(
    "tags",
    [[], None, "public", ["Public"], ["team:"], ["team:Infra"], ["all"], ["*"], [""], [1], ["public", None]],
    ids=repr,
)
def test_access_tags_invalidas_sao_recusadas_antes_de_consultar(env, tags):
    with pytest.raises(ValueError):
        retriever.search(QUERY, access_tags=tags)
    assert env.vs.calls == [] and env.lex_calls == []


@pytest.mark.parametrize("mode", ["vector", "hybrid"])
def test_filtro_de_acesso_vai_para_os_dois_ramos(env, monkeypatch, mode):
    monkeypatch.setattr(settings, "search_mode", mode)
    retriever.search(QUERY, access_tags=STAFF, category="REDE_VPN")
    assert env.vs.calls[0][3] == vf({"category": "REDE_VPN"}, tags=STAFF)
    if mode == "hybrid":
        assert env.lex_calls[0][2] == {"category": "REDE_VPN"}
        assert env.lex_calls[0][4] == STAFF


def test_filtro_extra_nao_pode_sobrescrever_acesso():
    with pytest.raises(ValueError):
        retriever.build_filters(None, {"access_tags": "internal"})


def test_tags_duplicadas_e_fora_de_ordem_sao_normalizadas(env, monkeypatch):
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    retriever.search(QUERY, access_tags=["public", "internal", "public"])
    assert env.lex_calls[0][4] == ["internal", "public"]


@pytest.mark.parametrize(
    ("tags", "scope"), [(["public"], "public"), (STAFF, "staff")]
)
def test_log_tem_escopo_e_contagem_sem_nomes_de_equipe(env, monkeypatch, caplog, tags, scope):
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    with caplog.at_level(logging.INFO, logger="triagem.rag"):
        _, trace = retriever.search_with_trace(QUERY, access_tags=tags)
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("retrieval "))
    assert f"scope={scope}" in line
    assert f"access_tags={len(tags)}" in line
    assert "infraestrutura" not in line and "team:" not in line
    assert trace.scope == scope and trace.access_tag_count == len(tags)
