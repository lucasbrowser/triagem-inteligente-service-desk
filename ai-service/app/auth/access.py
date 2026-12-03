"""Política de acesso da busca (spec 002: RF-15, RF-17; princípios 7, 8 e 9).

Converte o contexto de acesso do SOLICITANTE (recebido do backend no evento `ticket.created`) nas
`access_tags` que a busca pode retornar. Função pura e determinística: nunca lê texto de chamado,
documentos nem saída de modelo. Qualquer coisa fora do formato esperado cai no nível mais restrito.
"""
import re
from typing import Any

PUBLIC = "public"
INTERNAL = "internal"
TEAM_PREFIX = "team:"

STAFF_ROLES = frozenset({"ATENDENTE", "SUPERVISOR"})
CUSTOMER_ROLE = "CLIENTE"

TEAM_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")


def team_tag(team: str) -> str:
    return f"{TEAM_PREFIX}{team}"


def valid_team(value: Any) -> bool:
    return isinstance(value, str) and TEAM_NAME.fullmatch(value) is not None


def allowed_tags(ctx: Any) -> list[str]:
    """Tags visíveis para o contexto. Ausente, malformado ou papel desconhecido -> só público."""
    if not isinstance(ctx, dict):
        return [PUBLIC]
    role = ctx.get("role")
    if not isinstance(role, str) or role not in STAFF_ROLES:
        # CLIENTE ou qualquer valor desconhecido: só público (negar por padrão).
        return [PUBLIC]

    tags = {PUBLIC, INTERNAL}
    teams = ctx.get("teams")
    if isinstance(teams, list):
        tags.update(team_tag(t) for t in teams if valid_team(t))
    return sorted(tags)


def scope_of(tags: list[str]) -> str:
    """Rótulo para log, sem nomes de equipe: "public" (só público) ou "staff"."""
    return "staff" if INTERNAL in tags else "public"
