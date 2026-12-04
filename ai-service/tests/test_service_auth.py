"""Credencial de serviço nos endpoints internos (spec 002: RF-20, CA-21, C5, C6; plano §2.7)."""
import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import main
from app.config import settings
from app.schemas import ReviewRequest
from tests.conftest import TEST_SERVICE_TOKEN

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
DOC = {"docId": "d1", "title": "Doc", "category": "EMAIL", "content": "texto", "visibility": "PUBLICO"}
REVIEW = {"action": "approve", "reviewerId": "sub-da-ana"}


class _Snap:
    def __init__(self, values, nxt):
        self.values, self.next = values, nxt


class _FakeGraph:
    def __init__(self):
        self.invoked = []

    def get_state(self, cfg):
        if self.invoked:
            return _Snap({"status": "RESOLVED", "final_reply": "ok"}, ())
        return _Snap({"ticket_id": "T-1"}, ("human_review",))

    def invoke(self, cmd, cfg):
        self.invoked.append(cmd.resume)


@pytest.fixture
def env(monkeypatch):
    graph = _FakeGraph()
    ingested = []
    monkeypatch.setattr(main, "get_graph", lambda: graph)
    monkeypatch.setattr(main, "ingest_document", lambda *a, **k: ingested.append(a) or 1)
    client = TestClient(main.app)  # sem lifespan

    class Env:
        pass

    e = Env()
    e.client, e.graph, e.ingested = client, graph, ingested
    return e


BAD_HEADERS = [
    {},
    {"Authorization": ""},
    {"Authorization": "Bearer"},
    {"Authorization": "Bearer "},
    {"Authorization": "Bearer errado"},
    {"Authorization": f"Bearer {TEST_SERVICE_TOKEN}x"},
    {"Authorization": f"Basic {TEST_SERVICE_TOKEN}"},
    {"Authorization": TEST_SERVICE_TOKEN},
    {"X-Service-Token": TEST_SERVICE_TOKEN},
]


@pytest.mark.parametrize("headers", BAD_HEADERS, ids=repr)
def test_revisao_sem_credencial_valida_e_401(env, headers):
    r = env.client.post("/v1/tickets/T-1/review", json=REVIEW, headers=headers)
    assert r.status_code == 401
    assert r.json() == {"detail": "não autenticado"}
    assert env.graph.invoked == []  # grafo NÃO retomado


@pytest.mark.parametrize("headers", BAD_HEADERS, ids=repr)
def test_ingestao_sem_credencial_valida_e_401(env, headers):
    r = env.client.post("/v1/kb/ingest", json=DOC, headers=headers)
    assert r.status_code == 401
    assert env.ingested == []  # nada indexado


def test_servico_sem_token_configurado_sempre_nega(env, monkeypatch, service_headers):
    monkeypatch.setattr(settings, "service_token", None)
    assert env.client.post("/v1/kb/ingest", json=DOC, headers=service_headers).status_code == 401
    monkeypatch.setattr(settings, "service_token", SecretStr(""))
    assert env.client.post("/v1/kb/ingest", json=DOC, headers={"Authorization": "Bearer "}).status_code == 401
    assert env.ingested == []


def test_credencial_correta_libera(env, service_headers):
    r = env.client.post("/v1/tickets/T-1/review", json=REVIEW, headers=service_headers)
    assert r.status_code == 200, r.text
    assert env.graph.invoked == [{"action": "approve", "text": None, "reviewer_id": "sub-da-ana"}]
    assert env.client.post("/v1/kb/ingest", json=DOC, headers=service_headers).status_code == 200


def test_health_continua_aberto(env):
    assert env.client.get("/health").status_code == 200


@pytest.mark.parametrize("body", [{"action": "approve"}, {"action": "approve", "reviewerId": ""},
                                  {"action": "approve", "reviewerId": "   "}], ids=repr)
def test_revisor_e_obrigatorio(env, service_headers, body):  # C5
    r = env.client.post("/v1/tickets/T-1/review", json=body, headers=service_headers)
    assert r.status_code == 422
    assert env.graph.invoked == []


def test_log_nao_contem_o_token(env, caplog, service_headers):
    with caplog.at_level(logging.DEBUG):
        env.client.post("/v1/tickets/T-1/review", json=REVIEW, headers={"Authorization": "Bearer errado-123"})
        env.client.post("/v1/tickets/T-1/review", json=REVIEW, headers=service_headers)
    assert TEST_SERVICE_TOKEN not in caplog.text and "errado-123" not in caplog.text


def test_401_e_registrado_como_evento_de_seguranca_sem_valor(env, caplog):
    with caplog.at_level(logging.WARNING, logger="triagem.security"):
        env.client.post("/v1/kb/ingest", json=DOC, headers={"Authorization": "Bearer errado-456"})
    assert "auth_failed" in caplog.text and "/v1/kb/ingest" in caplog.text
    assert "errado-456" not in caplog.text


def test_contrato_review_call():  # mesmo arquivo usado pelo backend (C5)
    sample = json.loads((CONTRACTS / "review-call.json").read_text(encoding="utf-8"))
    assert set(sample) == {"action", "text", "reviewerId"}
    req = ReviewRequest.model_validate(sample)
    assert req.reviewer_id == sample["reviewerId"] and req.action == "edit"


DOC_PATHS = ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"]


@pytest.mark.parametrize("path", DOC_PATHS)
def test_documentacao_da_api_fechada_fora_do_local(env, monkeypatch, path):  # princípio 8
    monkeypatch.setattr(settings, "app_env", "production")
    assert env.client.get(path).status_code == 404


@pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
def test_documentacao_da_api_aberta_no_local(env, path):  # ajuda de desenvolvimento, só local
    assert env.client.get(path).status_code == 200


def test_rotas_abertas_sao_so_as_previstas():  # princípio 8: lista de permissões
    from fastapi.routing import APIRoute

    open_routes = {
        r.path for r in main.app.routes
        if isinstance(r, APIRoute) and "require_service_token" not in
        [d.call.__name__ for d in r.dependant.dependencies]
    }
    assert open_routes == {"/health"}
