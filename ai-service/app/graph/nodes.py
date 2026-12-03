from typing import Literal

from langgraph.types import interrupt

from app import llm
from app.auth.access import PUBLIC
from app.config import settings
from app.graph.state import TicketState
from app.pii import mask_pii as _mask
from app.rag import retriever


# ------------------------------------------------------------------ nós
def mask_pii(s: TicketState):
    return {"masked_text": _mask(s["text"]), "attempts": 0, "query": None}


def classify(s: TicketState):
    c = llm.classify(s["masked_text"])
    return {"category": c.category, "priority": c.priority, "sentiment": c.sentiment}


def retrieve(s: TicketState):
    # Na primeira tentativa filtra pela categoria; nas reescritas busca em toda a base.
    category = s.get("category") if s.get("attempts", 0) == 0 else None
    # Acesso (spec 002): tags definidas SÓ pelo worker a partir do evento; ausentes -> só público.
    access_tags = s.get("access_tags") or [PUBLIC]
    docs = retriever.search(s.get("query") or s["masked_text"], category=category, access_tags=access_tags)
    return {"docs": docs}


def grade_docs(s: TicketState):
    keep = set(llm.grade(s.get("query") or s["masked_text"], s["docs"]))
    return {"docs": [d for i, d in enumerate(s["docs"]) if i in keep]}


def rewrite_query(s: TicketState):
    return {
        "query": llm.rewrite(s["masked_text"], s.get("query")),
        "attempts": s.get("attempts", 0) + 1,
    }


def draft(s: TicketState):
    return {"draft": llm.draft(s["masked_text"], s["docs"])}


def verify(s: TicketState):
    v = llm.verify(s["masked_text"], s["docs"], s["draft"])
    # Afirmação sem sustentação nos trechos derruba a confiança.
    confidence = v.confidence if v.grounded else min(v.confidence, 0.4)
    return {"confidence": confidence}


def human_review(s: TicketState):
    """Pausa o grafo até o atendente decidir (retomado com Command(resume=...))."""
    decision = interrupt({"draft": s["draft"], "sources": s["docs"]})
    return {"decision": decision}


def escalate(s: TicketState):
    return {"decision": None}


def finish(s: TicketState):
    d = s.get("decision")
    if d is None:
        return {"status": "ESCALATED", "final_reply": None}
    if d["action"] == "approve":
        return {"status": "RESOLVED", "final_reply": s["draft"]}
    if d["action"] == "edit":
        return {"status": "RESOLVED", "final_reply": d["text"]}
    return {"status": "ESCALATED", "final_reply": None}  # reject


# ------------------------------------------------------------ roteamento
def route_after_grade(s: TicketState) -> Literal["draft", "rewrite_query", "escalate"]:
    if s.get("docs"):
        return "draft"
    if s.get("attempts", 0) < settings.max_rewrite_attempts:
        return "rewrite_query"
    return "escalate"


def route_after_verify(s: TicketState) -> Literal["human_review", "escalate"]:
    return "human_review" if s.get("confidence", 0.0) >= settings.confidence_threshold else "escalate"
