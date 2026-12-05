"""Congela o JSON de ticket.triaged (contrato com backend/.../messaging/Events.java).

Se este teste quebrar, o contrato mudou: só é permitido via spec, com mudança nos dois lados.
"""
import json

from app.schemas import Source, TicketTriaged

EXPECTED_TRIAGED = {
    "ticketId": str,
    "status": str,
    "category": str,
    "priority": str,
    "sentiment": str,
    "suggestedReply": str,
    "confidence": float,
    "sources": list,
}
EXPECTED_SOURCE = {"docId": str, "title": str, "snippet": str, "score": float}


def _payload() -> dict:
    event = TicketTriaged(
        ticket_id="T-1",
        status="AWAITING_REVIEW",
        category="REDE_VPN",
        priority="MEDIA",
        sentiment="NEUTRO",
        suggested_reply="Olá",
        confidence=0.9,
        sources=[Source(doc_id="reset-vpn", title="VPN", snippet="...", score=0.8123)],
    )
    return json.loads(event.model_dump_json(by_alias=True))


def test_campos_e_tipos_de_ticket_triaged():
    payload = _payload()
    assert set(payload) == set(EXPECTED_TRIAGED)
    for key, typ in EXPECTED_TRIAGED.items():
        assert isinstance(payload[key], typ), key


def test_campos_e_tipos_de_source():
    source = _payload()["sources"][0]
    assert set(source) == set(EXPECTED_SOURCE)
    for key, typ in EXPECTED_SOURCE.items():
        assert isinstance(source[key], typ), key


def test_escalonamento_minimo_continua_valido():
    payload = json.loads(TicketTriaged(ticket_id="T-2", status="ESCALATED").model_dump_json(by_alias=True))
    assert set(payload) == set(EXPECTED_TRIAGED)
    assert payload["sources"] == [] and payload["confidence"] == 0.0


# ---------------------------------------------------------------- ticket.created (spec 002, C1)
from pathlib import Path  # noqa: E402

from app.auth.access import allowed_tags  # noqa: E402
from app.schemas import TicketCreated  # noqa: E402

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"


def _created_sample() -> dict:
    # Arquivo compartilhado com o backend (EventsContractTest). Rode os testes com o repositório
    # inteiro montado: a ausência do arquivo é falha, não pulo.
    return json.loads((CONTRACTS / "ticket-created.json").read_text(encoding="utf-8"))


def test_ticket_created_formato_novo_com_contexto_de_acesso():
    sample = _created_sample()
    assert set(sample) == {
        "ticketId", "subject", "body", "channel", "customerId", "createdAt", "accessContext"
    }
    assert set(sample["accessContext"]) == {"role", "teams"}
    event = TicketCreated.model_validate(sample)
    assert event.ticket_id == sample["ticketId"]
    assert allowed_tags(event.access_context) == ["internal", "public", "team:infraestrutura"]


def test_ticket_created_formato_antigo_continua_valido():  # mensagens já na fila (CA-18)
    sample = _created_sample()
    del sample["accessContext"]
    event = TicketCreated.model_validate(sample)
    assert event.access_context is None
    assert allowed_tags(event.access_context) == ["public"]


def test_ticket_created_contexto_invalido_nao_invalida_a_mensagem():  # não vai para a DLQ
    for bad in ("SUPERVISOR", 1, ["ATENDENTE"], {"role": 3}):
        event = TicketCreated.model_validate({**_created_sample(), "accessContext": bad})
        assert allowed_tags(event.access_context) == ["public"]
