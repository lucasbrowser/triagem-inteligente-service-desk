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
