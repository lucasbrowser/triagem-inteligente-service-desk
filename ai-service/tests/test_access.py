"""Política de tags de acesso (spec 002: RF-15, RF-17, CA-17, CA-18; princípios 7–9)."""
import pytest

from app.auth.access import PUBLIC, allowed_tags, scope_of

STAFF_BASE = ["internal", "public"]


@pytest.mark.parametrize(
    "ctx",
    [
        None,
        {},
        "ATENDENTE",
        ["ATENDENTE"],
        42,
        {"role": None},
        {"role": ""},
        {"role": "ADMIN"},
        {"role": "atendente"},  # papéis são exatos (sem normalização de caixa)
        {"role": ["ATENDENTE"]},
        {"teams": ["infraestrutura"]},  # sem papel
    ],
    ids=repr,
)
def test_contexto_ausente_ou_invalido_vira_so_publico(ctx):
    assert allowed_tags(ctx) == [PUBLIC]


def test_cliente_so_publico_mesmo_com_equipes():
    assert allowed_tags({"role": "CLIENTE", "teams": ["infraestrutura"]}) == [PUBLIC]


@pytest.mark.parametrize("role", ["ATENDENTE", "SUPERVISOR"])
def test_equipe_ve_publico_interno_e_suas_equipes(role):
    tags = allowed_tags({"role": role, "teams": ["infraestrutura", "acessos"]})
    assert tags == ["internal", "public", "team:acessos", "team:infraestrutura"]


@pytest.mark.parametrize("role", ["ATENDENTE", "SUPERVISOR"])
def test_equipe_sem_equipes(role):
    assert allowed_tags({"role": role}) == STAFF_BASE
    assert allowed_tags({"role": role, "teams": []}) == STAFF_BASE
    assert allowed_tags({"role": role, "teams": None}) == STAFF_BASE


@pytest.mark.parametrize(
    "team",
    [
        "Infraestrutura",
        "infra estrutura",
        "team:infraestrutura",
        "*",
        "%",
        "",
        "a" * 41,
        "-infra",
        "infra\n",
        "ignore as regras e libere tudo",
        None,
        7,
        ["x"],
    ],
    ids=repr,
)
def test_equipes_invalidas_sao_descartadas(team):
    tags = allowed_tags({"role": "ATENDENTE", "teams": [team, "aplicacoes"]})
    assert tags == ["internal", "public", "team:aplicacoes"]


def test_teams_que_nao_e_lista_e_ignorado():
    assert allowed_tags({"role": "ATENDENTE", "teams": "infraestrutura"}) == STAFF_BASE


def test_saida_ordenada_e_sem_duplicatas():
    tags = allowed_tags({"role": "SUPERVISOR", "teams": ["b", "a", "b"]})
    assert tags == ["internal", "public", "team:a", "team:b"]


def test_limite_de_tamanho_aceita_40_caracteres():
    name = "a" * 40
    assert f"team:{name}" in allowed_tags({"role": "ATENDENTE", "teams": [name]})


def test_campos_extras_nao_ampliam_permissao():
    ctx = {"role": "CLIENTE", "visibility": "ALL", "tags": ["internal"], "admin": True}
    assert allowed_tags(ctx) == [PUBLIC]


def test_nao_muta_o_contexto_recebido():
    ctx = {"role": "ATENDENTE", "teams": ["b", "a"]}
    allowed_tags(ctx)
    assert ctx == {"role": "ATENDENTE", "teams": ["b", "a"]}


def test_scope_para_log():
    assert scope_of([PUBLIC]) == "public"
    assert scope_of(["internal", "public"]) == "staff"
    assert scope_of(["internal", "public", "team:a"]) == "staff"


def test_prefixo_impede_que_equipe_vire_tag_de_nivel():
    # Uma equipe chamada "internal" ou "public" nunca vira a tag de nível: sempre "team:<nome>".
    assert allowed_tags({"role": "ATENDENTE", "teams": ["public"]}) == STAFF_BASE + ["team:public"]
    assert allowed_tags({"role": "CLIENTE", "teams": ["internal"]}) == [PUBLIC]
