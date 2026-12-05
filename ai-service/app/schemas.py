from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic.alias_generators import to_camel

from app.rag.visibility import Visibility, parse_visibility

Category = Literal["REDE_VPN", "ACESSO_SENHA", "EMAIL", "HARDWARE", "SOFTWARE", "OUTROS"]
Priority = Literal["BAIXA", "MEDIA", "ALTA", "CRITICA"]
Sentiment = Literal["POSITIVO", "NEUTRO", "NEGATIVO"]


class CamelModel(BaseModel):
    """Contrato JSON em camelCase (compatível com o backend Java)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


# ---------- Eventos / API ----------
class TicketCreated(CamelModel):
    ticket_id: str
    subject: str
    body: str
    channel: str | None = None
    customer_id: str | None = None
    created_at: str | None = None
    # Contexto de acesso do solicitante, derivado do token no backend (spec 002, C1/RF-17).
    # Tipo livre DE PROPÓSITO: um contexto inválido não pode invalidar a mensagem (e mandá-la para a
    # DLQ); app.auth.access.allowed_tags o reduz ao nível mais restrito.
    access_context: Any = None


class Source(CamelModel):
    doc_id: str
    title: str
    snippet: str
    score: float


class TicketTriaged(CamelModel):
    ticket_id: str
    status: Literal["AWAITING_REVIEW", "ESCALATED"]
    category: str | None = None
    priority: str | None = None
    sentiment: str | None = None
    suggested_reply: str | None = None
    confidence: float = 0.0
    sources: list[Source] = []


class ReviewRequest(CamelModel):
    action: Literal["approve", "edit", "reject"]
    text: str | None = None
    # Identidade do revisor: sempre preenchida pelo backend a partir do token (spec 002, C5/RF-11).
    reviewer_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ReviewResponse(CamelModel):
    ticket_id: str
    status: Literal["RESOLVED", "ESCALATED"]
    final_reply: str | None = None


class KbDocument(CamelModel):
    doc_id: str
    title: str
    category: Category
    content: str
    visibility: str  # PUBLICO | INTERNO | EQUIPE (spec 002, RF-14 / C6)
    teams: list[str] | None = None  # obrigatório só para EQUIPE

    @model_validator(mode="after")
    def _check_visibility(self):
        parse_visibility(self.visibility, self.teams)  # ValueError -> 422
        return self

    def parsed_visibility(self) -> Visibility:
        return parse_visibility(self.visibility, self.teams)


# ---------- Saídas estruturadas do LLM ----------
class Classification(BaseModel):
    category: Category
    priority: Priority
    sentiment: Sentiment


class Grade(BaseModel):
    relevant_indices: list[int] = Field(description="Índices dos trechos que ajudam a responder")


class Verification(BaseModel):
    grounded: bool = Field(description="Toda afirmação da resposta está sustentada pelos trechos?")
    confidence: float = Field(ge=0, le=1)
    issues: list[str] = []
