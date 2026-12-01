"""Chamadas ao LLM (saída estruturada) com modo FAKE_LLM para rodar sem chave de API."""
import re
from functools import lru_cache

from app import prompts as P
from app.config import settings
from app.schemas import Classification, Grade, Verification


@lru_cache
def _chat():
    from langchain.chat_models import init_chat_model

    return init_chat_model(settings.llm_model, model_provider=settings.llm_provider, temperature=0)


def _as_text(resp) -> str:
    c = resp.content
    if isinstance(c, str):
        return c
    return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in c)


def _format_docs(docs: list[dict]) -> str:
    return "\n\n".join(f"[{i + 1}] {d['title']}\n{d['content']}" for i, d in enumerate(docs))


# ------------------------------------------------------------------ API
def classify(text: str) -> Classification:
    if settings.fake_llm:
        return _fake_classify(text)
    llm = _chat().with_structured_output(Classification)
    return llm.invoke([("system", P.CLASSIFY), ("human", text)])


def grade(query: str, docs: list[dict]) -> list[int]:
    """Devolve índices (base 0) dos trechos relevantes."""
    if not docs:
        return []
    if settings.fake_llm:
        return _fake_grade(query, docs)
    llm = _chat().with_structured_output(Grade)
    human = f"Pergunta:\n{query}\n\nTrechos:\n{_format_docs(docs)}"
    # O prompt numera os trechos a partir de 1; converte de volta para base 0.
    r = llm.invoke([("system", P.GRADE), ("human", human)])
    return [i - 1 for i in r.relevant_indices if 1 <= i <= len(docs)]


def rewrite(text: str, previous_query: str | None) -> str:
    if settings.fake_llm:
        return f"{previous_query or text} procedimento passo a passo"
    human = f"Chamado:\n{text}\n\nConsulta anterior:\n{previous_query or text}"
    return _as_text(_chat().invoke([("system", P.REWRITE), ("human", human)])).strip()


def draft(text: str, docs: list[dict]) -> str:
    if settings.fake_llm:
        d = docs[0]
        return (
            f"Olá! Encontrei este procedimento na base de conhecimento ({d['title']}) [1]:\n\n"
            f"{d['snippet']}\n\nSe o problema persistir, responda este chamado."
        )
    human = f"Chamado:\n{text}\n\nTrechos:\n{_format_docs(docs)}"
    return _as_text(_chat().invoke([("system", P.DRAFT), ("human", human)])).strip()


def verify(text: str, docs: list[dict], answer: str) -> Verification:
    if settings.fake_llm:
        return Verification(grounded=bool(docs), confidence=0.9 if docs else 0.2)
    llm = _chat().with_structured_output(Verification)
    human = f"Chamado:\n{text}\n\nTrechos:\n{_format_docs(docs)}\n\nResposta:\n{answer}"
    return llm.invoke([("system", P.VERIFY), ("human", human)])


# ------------------------------------------------------------ modo fake
_KEYWORDS = [
    ("REDE_VPN", ("vpn", "rede", "wifi", "wi-fi")),
    ("ACESSO_SENHA", ("senha", "login", "acesso", "bloquead")),
    ("EMAIL", ("email", "e-mail", "outlook", "caixa de entrada")),
    ("HARDWARE", ("impressora", "notebook", "teclado", "mouse", "monitor")),
    ("SOFTWARE", ("instal", "software", "aplicativo", "sistema")),
]


def _fake_classify(text: str) -> Classification:
    t = text.lower()
    category = next((cat for cat, kws in _KEYWORDS if any(k in t for k in kws)), "OUTROS")
    if any(k in t for k in ("fora do ar", "todos", "parado")):
        priority = "CRITICA"
    elif any(k in t for k in ("urgente", "não consigo trabalhar", "nao consigo trabalhar")):
        priority = "ALTA"
    else:
        priority = "MEDIA"
    sentiment = "NEGATIVO" if any(k in t for k in ("absurdo", "péssimo", "pessimo", "irritad")) else "NEUTRO"
    return Classification(category=category, priority=priority, sentiment=sentiment)


def _fake_grade(query: str, docs: list[dict]) -> list[int]:
    words = set(re.findall(r"\w{5,}", query.lower()))
    return [i for i, d in enumerate(docs) if any(w in d["content"].lower() for w in words)]
