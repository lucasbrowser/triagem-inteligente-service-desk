"""Testa o grafo de ponta a ponta com MemorySaver, LLM fake e busca simulada (sem Postgres)."""
import pytest

pytest.importorskip("langgraph")

from langgraph.checkpoint.memory import MemorySaver  # noqa: E402
from langgraph.types import Command  # noqa: E402

from app.config import settings  # noqa: E402
from app.graph import nodes  # noqa: E402
from app.graph.builder import build_graph  # noqa: E402
from app.rag import retriever  # noqa: E402

DOC = {
    "doc_id": "reset-vpn",
    "title": "Como resolver erro de autenticação na VPN",
    "snippet": "Feche o cliente, verifique a senha e importe o perfil novamente.",
    "content": "Quando a VPN não conectar, verifique a autenticação e importe o perfil novamente.",
    "score": 0.9,
}
CFG = {"configurable": {"thread_id": "T-1"}}
TEXT = "VPN não conecta\n\nDá erro de autenticação ao entrar na rede."


@pytest.fixture(autouse=True)
def _fake(monkeypatch):
    monkeypatch.setattr(settings, "fake_llm", True)


def _run(monkeypatch, docs):
    monkeypatch.setattr(retriever, "search", lambda *a, **k: docs)
    g = build_graph(MemorySaver())
    g.invoke({"ticket_id": "T-1", "text": TEXT}, CFG)
    return g


def test_pausa_para_revisao_e_aprova(monkeypatch):
    g = _run(monkeypatch, [DOC])
    snap = g.get_state(CFG)
    assert snap.next == ("human_review",)
    assert snap.values["category"] == "REDE_VPN"
    assert snap.values["confidence"] >= settings.confidence_threshold

    g.invoke(Command(resume={"action": "approve"}), CFG)
    v = g.get_state(CFG).values
    assert v["status"] == "RESOLVED"
    assert v["final_reply"] == v["draft"]


def test_edicao_do_atendente_vira_resposta_final(monkeypatch):
    g = _run(monkeypatch, [DOC])
    g.invoke(Command(resume={"action": "edit", "text": "Resposta ajustada"}), CFG)
    assert g.get_state(CFG).values["final_reply"] == "Resposta ajustada"


def test_rejeicao_escala(monkeypatch):
    g = _run(monkeypatch, [DOC])
    g.invoke(Command(resume={"action": "reject"}), CFG)
    assert g.get_state(CFG).values["status"] == "ESCALATED"


def test_sem_documentos_reescreve_e_escala(monkeypatch):
    g = _run(monkeypatch, [])
    snap = g.get_state(CFG)
    assert snap.next == ()
    assert snap.values["status"] == "ESCALATED"
    assert snap.values["attempts"] == settings.max_rewrite_attempts


def test_roteamento_por_confianca():
    assert nodes.route_after_verify({"confidence": 0.9}) == "human_review"
    assert nodes.route_after_verify({"confidence": 0.5}) == "escalate"


def test_checkpoint_anterior_a_002_retoma_com_revisor_autenticado(monkeypatch, service_headers):  # CA-31
    """Chamado pausado ANTES da implantação (estado sem access_tags nem revisor) é revisado depois dela."""
    from fastapi.testclient import TestClient

    from app import main

    g = _run(monkeypatch, [DOC])  # entrada no formato antigo: sem access_tags
    assert "access_tags" not in g.get_state(CFG).values
    monkeypatch.setattr(main, "get_graph", lambda: g)

    r = TestClient(main.app).post(
        "/v1/tickets/T-1/review", json={"action": "approve", "reviewerId": "sub-atendente-carla"},
        headers=service_headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "RESOLVED"
    v = g.get_state(CFG).values
    assert v["decision"]["reviewer_id"] == "sub-atendente-carla"
