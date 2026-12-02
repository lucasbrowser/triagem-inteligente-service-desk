import pytest
from langchain_core.documents import Document
from sqlalchemy import text

from app.rag.schema import ensure_lexical_schema
from app.rag.store import sql_engine

pytestmark = pytest.mark.db


def _scalar(sql: str, **params):
    with sql_engine().connect() as conn:
        return conn.execute(text(sql), params).scalar()


def test_idempotente_cria_coluna_e_indice(isolated_collection):
    ensure_lexical_schema()
    ensure_lexical_schema()
    assert _scalar(
        "SELECT count(*) FROM information_schema.columns "
        "WHERE table_name = 'langchain_pg_embedding' AND column_name = 'document_tsv'"
    ) == 1
    assert _scalar("SELECT count(*) FROM pg_indexes WHERE indexname = 'ix_embedding_document_tsv'") == 1


def test_preenche_linhas_existentes_antes_da_migracao(isolated_collection):
    with sql_engine().begin() as conn:
        conn.execute(text("ALTER TABLE langchain_pg_embedding DROP COLUMN IF EXISTS document_tsv"))
    isolated_collection.add_documents(
        [Document(page_content="Erro de autenticação na VPN", metadata={"doc_id": "d1"})], ids=["d1:0"]
    )
    ensure_lexical_schema()
    assert _scalar("SELECT document_tsv IS NOT NULL FROM langchain_pg_embedding WHERE id = 'd1:0'") is True


def test_add_documents_continua_funcionando_com_coluna_gerada(isolated_collection):
    ensure_lexical_schema()
    isolated_collection.add_documents(
        [Document(page_content="Outlook não sincroniza", metadata={"doc_id": "d2"})], ids=["d2:0"]
    )
    # upsert (mesmo id) também precisa recalcular a coluna
    isolated_collection.add_documents(
        [Document(page_content="Impressora sem toner", metadata={"doc_id": "d2"})], ids=["d2:0"]
    )
    assert _scalar("SELECT document_tsv::text FROM langchain_pg_embedding WHERE id = 'd2:0'") == (
        _scalar("SELECT to_tsvector('public.pt_unaccent', 'Impressora sem toner')::text")
    )


def test_portugues_sem_acento_e_com_stemming(isolated_collection):
    ensure_lexical_schema()
    same = "SELECT to_tsvector('public.pt_unaccent', :a) = to_tsvector('public.pt_unaccent', :b)"
    assert _scalar(same, a="autenticação", b="autenticacao") is True
    assert _scalar(same, a="AUTENTICAÇÃO", b="autenticacao") is True
    assert _scalar(
        "SELECT to_tsvector('public.pt_unaccent', 'não consigo conectar') "
        "@@ to_tsquery('public.pt_unaccent', 'conecta')"
    ) is True
