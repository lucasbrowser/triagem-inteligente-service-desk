"""Nível de visibilidade dos documentos da base (spec 002: RF-14; plano §2.6).

Cada documento declara PUBLICO, INTERNO ou EQUIPE (com equipes). Cada trecho indexado recebe
`access_tags`, que é o campo usado pelo filtro de acesso da busca:

    PUBLICO -> ["public"]    INTERNO -> ["internal"]    EQUIPE -> ["team:<t>", ...]

Declaração ausente ou inválida é ERRO (nada é indexado): negar por padrão.
"""
from dataclasses import dataclass
from typing import Iterable

from app.auth.access import INTERNAL, PUBLIC, team_tag, valid_team

LEVELS = ("PUBLICO", "INTERNO", "EQUIPE")
_FM = "---"
_KEYS = {"visibility", "teams"}


@dataclass(frozen=True)
class Visibility:
    level: str
    teams: tuple[str, ...] = ()

    @property
    def access_tags(self) -> list[str]:
        if self.level == "PUBLICO":
            return [PUBLIC]
        if self.level == "INTERNO":
            return [INTERNAL]
        return [team_tag(t) for t in self.teams]

    def metadata(self) -> dict:
        return {"visibility": self.level, "teams": list(self.teams), "access_tags": self.access_tags}


def parse_visibility(level: object, teams: Iterable[object] | None = None) -> Visibility:
    if not isinstance(level, str) or level not in LEVELS:
        raise ValueError(f"nível de visibilidade inválido: {level!r} (use {', '.join(LEVELS)})")
    team_list = list(teams or [])
    for t in team_list:
        if not valid_team(t):
            raise ValueError(f"equipe inválida: {t!r}")
    unique = tuple(sorted(set(team_list)))
    if level == "EQUIPE" and not unique:
        raise ValueError("nível EQUIPE exige ao menos uma equipe")
    if level != "EQUIPE" and unique:
        raise ValueError(f"equipes só são permitidas no nível EQUIPE (recebido {level})")
    return Visibility(level, unique)


def parse_document(text: str) -> tuple[Visibility, str]:
    """Separa o front matter (obrigatório, na 1ª linha) do corpo do documento.

    Formato mínimo, sem dependência de YAML:
        ---
        visibility: EQUIPE        # comentário opcional
        teams: infraestrutura, acessos
        ---
    """
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != _FM:
        raise ValueError("documento sem front matter de visibilidade (a 1ª linha deve ser '---')")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == _FM)
    except StopIteration:
        raise ValueError("front matter sem a linha de fechamento '---'") from None

    values: dict[str, str] = {}
    for raw in lines[1:end]:
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" not in line:
            raise ValueError(f"linha inválida no front matter: {raw.strip()!r}")
        key, value = (p.strip() for p in line.split(":", 1))
        if key not in _KEYS:
            raise ValueError(f"chave desconhecida no front matter: {key!r}")
        if key in values:
            raise ValueError(f"chave repetida no front matter: {key!r}")
        values[key] = value

    teams = [t.strip() for t in values["teams"].split(",")] if values.get("teams") else None
    vis = parse_visibility(values.get("visibility"), teams)
    body = "\n".join(lines[end + 1 :])
    return vis, body
