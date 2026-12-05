import pytest
from sqlalchemy import text

from app.rag import reindex
from app.rag.lexical import lexical_search
from app.rag.store import collection_id, embeddings, sql_engine

pytestmark = pytest.mark.db

KB = {
    "REDE_VPN/vpn-809.md": "---\nvisibility: PUBLICO\n---\n# Erro 809 na VPN\n\nA porta L2TP está bloqueada pelo firewall.",
    "EMAIL/outlook.md": "---\nvisibility: PUBLICO\n---\n# Outlook não sincroniza\n\nRecrie o perfil do Outlook.",
}


@pytest.fixture
def kb_dir(tmp_path):
    for rel, content in KB.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return tmp_path


def _rows():
    with sql_engine().connect() as conn:
        cid = collection_id(conn)
        return conn.execute(
            text("SELECT id, document FROM langchain_pg_embedding WHERE collection_id = CAST(:c AS uuid) ORDER BY id"),
            {"c": cid},
        ).all()


def test_reindexa_base_antiga_e_e_idempotente(isolated_collection, kb_dir, capsys):  # CA-14
    with sql_engine().begin() as conn:  # base "de antes": sem a coluna lexical
        conn.execute(text("ALTER TABLE langchain_pg_embedding DROP COLUMN IF EXISTS document_tsv"))

    assert reindex.main([str(kb_dir)]) == 0
    first = _rows()
    assert len(first) == 2
    assert "document_tsv nulos: 0" in capsys.readouterr().out

    for _id, document in first:  # encontrável pelos dois ramos
        qvec = embeddings().embed_query(document)
        assert _id in [h.id for h in lexical_search(document, qvec, {}, 10, ["public"])]
        assert isolated_collection.similarity_search_with_score_by_vector(qvec, k=1)[0][0].id == _id

    assert reindex.main([str(kb_dir)]) == 0
    assert _rows() == first  # segunda execução não muda nem duplica


def test_reindexa_sem_pasta_so_aplica_schema(isolated_collection, capsys):
    assert reindex.main([]) == 0
    assert "document_tsv nulos: 0" in capsys.readouterr().out


def test_falha_retorna_codigo_diferente_de_zero(isolated_collection, monkeypatch, capsys):
    def boom():
        raise RuntimeError("permission denied to create extension")

    monkeypatch.setattr(reindex, "ensure_lexical_schema", boom)
    assert reindex.main([]) != 0
    assert "falhou" in capsys.readouterr().err
