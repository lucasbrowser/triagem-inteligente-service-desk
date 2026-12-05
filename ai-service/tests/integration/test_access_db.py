"""Filtro de acesso na consulta, com Postgres real (spec 002: RF-16, RF-19; CA-15, CA-16, CA-19, CA-20).

Cada documento restrito é o MAIS relevante para a consulta que cita o seu marcador. Mesmo assim, ele
só pode voltar para quem tem a tag; e trechos sem `access_tags` (base antiga) nunca voltam.
"""
import json

import pytest
from langchain_core.documents import Document
from sqlalchemy import text

from app.auth.access import allowed_tags
from app.rag import retriever
from app.rag.ingest import ingest_document
from app.rag.lexical import lexical_search
from app.rag.schema import ensure_lexical_schema
from app.rag.store import embeddings, sql_engine
from app.rag.visibility import parse_visibility

pytestmark = pytest.mark.db

DOCS = [
    # doc_id, categoria, visibilidade, conteúdo
    ("pub-vpn", "REDE_VPN", ("PUBLICO", None), "A VPN não conecta: teste em outra rede e confira a senha."),
    ("pub-mfa", "ACESSO_SENHA", ("PUBLICO", None), "Troca de celular do MFA: use o portal de autoatendimento."),
    ("int-atlas", "ACESSO_SENHA", ("INTERNO", None), "Rotina ATLADM7731 reativa usuário bloqueado no Atlas."),
    ("eq-infra", "REDE_VPN", ("EQUIPE", ["infraestrutura"]), "Janela CONCN24471 para reiniciar o concentrador de VPN."),
    ("eq-acessos", "ACESSO_SENHA", ("EQUIPE", ["acessos"]), "Rotina MFAADM5590 gera código de recuperação do MFA."),
    ("eq-ambas", "REDE_VPN", ("EQUIPE", ["acessos", "infraestrutura"]), "Contingência CONJUNTA8800 de VPN e MFA."),
]
MARKERS = {"int-atlas": "ATLADM7731", "eq-infra": "CONCN24471", "eq-acessos": "MFAADM5590", "eq-ambas": "CONJUNTA8800"}
QUERY_ALL = " ".join(MARKERS.values()) + " vpn mfa atlas concentrador"

CTX = {
    "cliente": {"role": "CLIENTE", "teams": ["infraestrutura", "acessos"]},  # equipes ignoradas
    "sem-contexto": None,
    "atendente-aplicacoes": {"role": "ATENDENTE", "teams": ["aplicacoes"]},
    "atendente-infra": {"role": "ATENDENTE", "teams": ["infraestrutura"]},
    "supervisor": {"role": "SUPERVISOR", "teams": ["infraestrutura", "aplicacoes", "acessos"]},
}
VISIBLE = {
    "cliente": {"pub-vpn", "pub-mfa"},
    "sem-contexto": {"pub-vpn", "pub-mfa"},
    "atendente-aplicacoes": {"pub-vpn", "pub-mfa", "int-atlas"},
    "atendente-infra": {"pub-vpn", "pub-mfa", "int-atlas", "eq-infra", "eq-ambas"},
    "supervisor": {d for d, *_ in DOCS},
}


@pytest.fixture
def kb(isolated_collection):
    ensure_lexical_schema()
    for doc_id, category, (level, teams), content in DOCS:
        ingest_document(doc_id, doc_id.upper(), category, content, parse_visibility(level, teams))
    return isolated_collection


def _ids(results):
    return {d["doc_id"] for d in results}


@pytest.mark.parametrize("who", sorted(CTX))
@pytest.mark.parametrize("mode", ["vector", "hybrid"])
@pytest.mark.parametrize("category", [None, "REDE_VPN"])
def test_so_devolve_o_permitido(kb, who, mode, category):  # CA-15, CA-16, CA-20
    tags = allowed_tags(CTX[who])
    out, _ = retriever.search_with_trace(
        QUERY_ALL, category=category, k=20, access_tags=tags, mode=mode, rerank=False
    )
    allowed = VISIBLE[who]
    if category:
        allowed = {d for d, cat, *_ in DOCS if cat == category} & allowed
    assert _ids(out) <= allowed
    for doc_id, marker in MARKERS.items():
        if doc_id not in allowed:
            assert all(marker not in d["content"] and marker not in d["snippet"] for d in out), marker


@pytest.mark.parametrize("who", sorted(CTX))
def test_controle_positivo_documento_permitido_e_encontrado(kb, who):  # o filtro não esconde demais
    tags = allowed_tags(CTX[who])
    out = retriever.search(QUERY_ALL, k=20, access_tags=tags)
    assert _ids(out) == VISIBLE[who]


@pytest.mark.parametrize("who", sorted(CTX))
def test_paridade_entre_ramos(kb, who):
    """Os dois ramos aplicam o MESMO filtro: o conjunto elegível de cada um é o permitido."""
    tags = allowed_tags(CTX[who])
    qvec = embeddings().embed_query(QUERY_ALL)
    from app.rag.store import vector_store

    vec = vector_store().similarity_search_with_score_by_vector(
        qvec, k=50, filter=retriever.vector_filter({}, tags)
    )
    lex = lexical_search(QUERY_ALL, qvec, {}, 50, tags)
    assert {d.metadata["doc_id"] for d, _ in vec} == VISIBLE[who]
    assert {h.metadata["doc_id"] for h in lex} == VISIBLE[who]


def test_trecho_sem_access_tags_e_invisivel(kb):  # CA-19 (base indexada antes da 002)
    from app.rag.store import vector_store

    legacy = Document(
        page_content="Legado LEGADO9911 sobre VPN",
        metadata={"doc_id": "legado", "title": "Legado", "category": "REDE_VPN"},
    )
    vector_store().add_documents([legacy], ids=["legacy:legado:0"])
    for who in CTX:
        for mode in ("vector", "hybrid"):
            out, _ = retriever.search_with_trace(
                "LEGADO9911 vpn", k=20, access_tags=allowed_tags(CTX[who]), mode=mode, rerank=False
            )
            assert "legado" not in _ids(out), (who, mode)


def test_metadados_gravados(kb):
    with sql_engine().connect() as conn:
        rows = conn.execute(
            text("SELECT e.cmetadata FROM langchain_pg_embedding e JOIN langchain_pg_collection c "
                 "ON c.uuid = e.collection_id WHERE c.name = :n"),
            {"n": kb.collection_name},
        ).all()
    by_doc = {json.loads(r[0])["doc_id"] if isinstance(r[0], str) else r[0]["doc_id"]: r[0] for r in rows}
    assert by_doc["eq-ambas"]["access_tags"] == ["team:acessos", "team:infraestrutura"]
    assert by_doc["int-atlas"]["visibility"] == "INTERNO"
    assert by_doc["pub-vpn"]["access_tags"] == ["public"]
