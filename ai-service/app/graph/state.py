from typing import TypedDict


class TicketState(TypedDict, total=False):
    ticket_id: str
    text: str  # original (nunca vai para o LLM)
    masked_text: str  # texto com PII mascarada
    query: str | None  # consulta reescrita
    category: str | None
    priority: str | None
    sentiment: str | None
    docs: list[dict]
    attempts: int
    draft: str | None
    confidence: float
    decision: dict | None  # {"action": "approve|edit|reject", "text": ..., "reviewer_id": ...}
    status: str | None  # RESOLVED | ESCALATED (definido em finish)
    final_reply: str | None
