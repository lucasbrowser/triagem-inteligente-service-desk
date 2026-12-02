"""Conjunto de avaliação de recuperação (RF-11, CA-24)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "evals" / "retrieval_dataset.jsonl"
KB_DOCS = {p.stem: p.parent.name for p in (ROOT / "kb").rglob("*.md")}
CATEGORIES = {"REDE_VPN", "ACESSO_SENHA", "EMAIL", "HARDWARE", "SOFTWARE"}


def _rows():
    lines = [line for line in DATASET.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [json.loads(line) for line in lines]


def test_tamanho_e_ids_unicos():
    rows = _rows()
    assert 40 <= len(rows) <= 60
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids))


def test_campos_obrigatorios():
    for r in _rows():
        assert set(r) == {"id", "query", "category", "relevant_doc_ids", "kind", "key_terms"}, r["id"]
        assert r["query"].strip(), r["id"]
        assert r["relevant_doc_ids"], r["id"]
        assert r["key_terms"], r["id"]
        assert r["category"] is None or r["category"] in CATEGORIES, r["id"]


def test_documentos_relevantes_existem_e_categoria_bate():
    for r in _rows():
        for doc_id in r["relevant_doc_ids"]:
            assert doc_id in KB_DOCS, f"{r['id']}: {doc_id} não existe em kb/"
            if r["category"]:
                assert KB_DOCS[doc_id] == r["category"], r["id"]


def test_cobre_as_cinco_categorias():
    covered = {KB_DOCS[d] for r in _rows() for d in r["relevant_doc_ids"]}
    assert covered == CATEGORIES


def test_proporcao_literal_parafrase():
    rows = _rows()
    assert {r["kind"] for r in rows} == {"literal", "paraphrase"}
    literal = sum(r["kind"] == "literal" for r in rows) / len(rows)
    assert 0.4 <= literal <= 0.6


def test_literal_contem_termo_chave_e_parafrase_nao():
    for r in _rows():
        q = r["query"].lower()
        has_key = any(term.lower() in q for term in r["key_terms"])
        if r["kind"] == "literal":
            assert has_key, f"{r['id']}: consulta literal sem termo-chave"
        else:
            assert not has_key, f"{r['id']}: paráfrase contém termo-chave"


def test_sem_pii():
    from app.pii import mask_pii

    for r in _rows():
        assert mask_pii(r["query"]) == r["query"], r["id"]
