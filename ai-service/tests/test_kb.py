"""Base de conhecimento de exemplo (RF-11, D4): tamanho, cobertura, formato e ausência de PII."""
from pathlib import Path

import pytest

from app.pii import mask_pii

KB = Path(__file__).resolve().parents[1] / "kb"
CATEGORIES = {"REDE_VPN", "ACESSO_SENHA", "EMAIL", "HARDWARE", "SOFTWARE"}
FILES = sorted(KB.rglob("*.md"))


def test_quantidade_de_documentos():
    assert 15 <= len(FILES) <= 20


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
def test_comeca_com_titulo(path):
    assert path.read_text(encoding="utf-8").startswith("# ")


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_sem_pii(path):
    content = path.read_text(encoding="utf-8")
    assert mask_pii(content) == content
