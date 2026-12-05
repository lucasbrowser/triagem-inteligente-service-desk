"""Base de conhecimento de exemplo.

Spec 001 (RF-11, D4): tamanho, cobertura, formato e ausência de PII.
Spec 002 (RF-14, Q3): visibilidade declarada em todos os documentos e documentos restritos com
marcadores únicos para os testes de vazamento.
"""
from pathlib import Path

import pytest

from app.pii import mask_pii
from app.rag.visibility import parse_document

KB = Path(__file__).resolve().parents[1] / "kb"
CATEGORIES = {"REDE_VPN", "ACESSO_SENHA", "EMAIL", "HARDWARE", "SOFTWARE"}
FILES = sorted(KB.rglob("*.md"))

# doc_id -> (categoria, nível, equipes, marcador)  — plano 002 §3
RESTRICTED = {
    "atlas-desbloqueio-administrativo": ("ACESSO_SENHA", "INTERNO", (), "ATL-ADM-7731"),
    "vpn-concentrador-n2": ("REDE_VPN", "EQUIPE", ("infraestrutura",), "CONC-N2-4471"),
    "mfa-reset-administrativo": ("ACESSO_SENHA", "EQUIPE", ("acessos",), "MFA-ADM-5590"),
}
MARKERS = [m for *_, m in RESTRICTED.values()]


def _parsed(path):
    return parse_document(path.read_text(encoding="utf-8"))


def test_quantidade_de_documentos():
    assert 15 <= len(FILES) <= 25


def test_todas_as_categorias_com_pelo_menos_dois_documentos():
    per_category = {c: 0 for c in CATEGORIES}
    for f in FILES:
        assert f.parent.name in CATEGORIES, f"pasta desconhecida: {f.parent.name}"
        per_category[f.parent.name] += 1
    assert all(n >= 2 for n in per_category.values()), per_category


def test_doc_ids_unicos():
    stems = [f.stem for f in FILES]
    assert len(stems) == len(set(stems))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_visibilidade_declarada_e_corpo_comeca_com_titulo(path):
    _vis, body = _parsed(path)  # ValueError = front matter ausente/inválido
    assert body.startswith("# ")


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_sem_pii(path):
    content = path.read_text(encoding="utf-8")
    assert mask_pii(content) == content


@pytest.mark.parametrize("doc_id", sorted(RESTRICTED))
def test_documentos_restritos(doc_id):
    category, level, teams, marker = RESTRICTED[doc_id]
    path = KB / category / f"{doc_id}.md"
    vis, body = _parsed(path)
    assert (vis.level, vis.teams) == (level, teams)
    assert marker in body


def test_demais_documentos_sao_publicos():
    for f in FILES:
        if f.stem not in RESTRICTED:
            assert _parsed(f)[0].level == "PUBLICO", f.stem


@pytest.mark.parametrize("marker", MARKERS)
def test_marcador_aparece_so_no_seu_documento(marker):
    owners = [f.stem for f in FILES if marker in f.read_text(encoding="utf-8")]
    expected = [d for d, (*_, m) in RESTRICTED.items() if m == marker]
    assert owners == expected
