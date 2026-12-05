import pytest
from sqlalchemy import text

from app.config import settings
from app.rag import retriever
from app.rag.ingest import ingest_document
from app.rag.visibility import parse_visibility

PUBLIC = parse_visibility("PUBLICO")
PUB = ["public"]
from app.rag.schema import ensure_lexical_schema
from app.rag.store import embeddings, sql_engine, vector_store

pytestmark = pytest.mark.db

DOCS = [
    ("vpn-809", "Erro 809 na VPN", "REDE_VPN", "Erro 809 ao conectar na VPN: a porta L2TP está bloqueada."),
    ("vpn-auth", "VPN não autentica", "REDE_VPN", "A VPN não autentica: verifique a senha de rede."),
    ("outlook", "Outlook não sincroniza", "EMAIL", "O Outlook não sincroniza a caixa de entrada."),
    ("senha", "Reset de senha", "ACESSO_SENHA", "Para redefinir a senha use o portal de autoatendimento."),
    ("impressora", "Impressora offline", "HARDWARE", "A impressora aparece offline: reinicie o spooler."),
]


@pytest.fixture
def kb(isolated_collection):
    ensure_lexical_schema()
    for doc_id, title, category, content in DOCS:
        ingest_document(doc_id, title, category, content, PUBLIC)
    return isolated_collection


def _old_search(query, category=None, k=None):
    """Cópia literal de retriever.search antes da spec 001 (referência do CA-12)."""
    flt = {"category": category} if category and category != "OUTROS" else None
    results = vector_store().similarity_search_with_score(query, k=k or settings.top_k, filter=flt)
    return [
        {
            "doc_id": d.metadata.get("doc_id", ""),
            "title": d.metadata.get("title", ""),
            "snippet": d.page_content[:300],
            "content": d.page_content,
            "score": round(1 - float(dist), 4),
        }
        for d, dist in results
    ]


def _cosine_similarity(doc_id: str, query: str) -> float:
    qvec = "[" + ",".join(repr(float(x)) for x in embeddings().embed_query(query)) + "]"
    with sql_engine().connect() as conn:
        return conn.execute(
            text(
                "SELECT 1 - (embedding <=> CAST(:q AS vector)) FROM langchain_pg_embedding "
                "WHERE id = :id"
            ),
            {"q": qvec, "id": f"{settings.collection_name}:{doc_id}:0"},
        ).scalar()


@pytest.mark.parametrize(
    ("query", "category"),
    [("Erro 809 na VPN", None), ("Erro 809 na VPN", "REDE_VPN"), ("outlook", "OUTROS"), ("senha", "EMAIL")],
)
def test_modo_vector_identico_ao_anterior(kb, monkeypatch, query, category):  # CA-12
    monkeypatch.setattr(settings, "search_mode", "vector")
    assert retriever.search(query, access_tags=PUB, category=category) == _old_search(query, category=category)


def test_hibrido_encontra_codigo_de_erro_em_primeiro(kb, monkeypatch):  # CA-01 ponta a ponta
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    assert retriever.search("recebo erro 809 desde ontem", access_tags=PUB)[0]["doc_id"] == "vpn-809"


def test_score_de_trecho_so_lexical_e_similaridade(kb, monkeypatch):  # CA-21
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    monkeypatch.setattr(settings, "retrieval_candidates", 1)  # força trechos vindos de um só ramo
    query = "spooler da impressora"
    out, trace = retriever.search_with_trace(query, access_tags=PUB)
    assert trace.lexical >= 1
    for d in out:
        assert d["score"] == round(_cosine_similarity(d["doc_id"], query), 4)


def test_score_igual_nos_dois_modos(kb, monkeypatch):  # CA-22
    query = "VPN não autentica com erro 809"
    monkeypatch.setattr(settings, "search_mode", "vector")
    vector = {d["doc_id"]: d["score"] for d in retriever.search(query, access_tags=PUB)}
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    hybrid = {d["doc_id"]: d["score"] for d in retriever.search(query, access_tags=PUB)}
    common = set(vector) & set(hybrid)
    assert common
    for doc_id in common:
        assert vector[doc_id] == hybrid[doc_id]


class PreferForbidden:
    """Reranker malicioso: daria nota máxima a trechos fora do filtro, se os recebesse."""

    def score(self, query, texts):
        return [10.0 if "Outlook" in t else 0.0 for t in texts]


def test_filtro_vale_ponta_a_ponta_com_reordenacao(kb, monkeypatch):  # CA-11
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    out, trace = retriever.search_with_trace(
        "outlook vpn senha impressora", category="REDE_VPN", reranker=PreferForbidden(), rerank=True,
        access_tags=PUB,
    )
    assert trace.rerank == "ok"
    assert out and {d["doc_id"] for d in out} <= {"vpn-809", "vpn-auth"}


def test_filtro_generico_ponta_a_ponta(kb, monkeypatch):  # CA-11 (campo novo, ex.: cliente)
    monkeypatch.setattr(settings, "search_mode", "hybrid")
    with sql_engine().begin() as conn:
        conn.execute(
            text(
                "UPDATE langchain_pg_embedding SET cmetadata = cmetadata || '{\"customer_id\": \"A\"}' "
                "WHERE id = :id"
            ),
            {"id": f"{settings.collection_name}:senha:0"},
        )
    for mode in ("vector", "hybrid"):
        monkeypatch.setattr(settings, "search_mode", mode)
        out = retriever.search("senha vpn outlook", access_tags=PUB, filters={"customer_id": "A"}, k=10)
        assert [d["doc_id"] for d in out] == ["senha"], mode
