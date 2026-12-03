import pytest
from langchain_core.documents import Document
from sqlalchemy import text

from app.rag.ingest import ingest_document
from app.rag.visibility import parse_visibility

PUBLIC = parse_visibility("PUBLICO")
from app.rag.lexical import lexical_search
from app.rag.schema import ensure_lexical_schema
from app.rag.store import collection_id, embeddings, sql_engine

pytestmark = pytest.mark.db

PARAGRAPH = "Procedimento de impressora térmica modelo ZEBRA-ANTIGA com calibração manual. " * 12
LONG = "\n\n".join([PARAGRAPH, PARAGRAPH, PARAGRAPH])  # > 800 caracteres por bloco -> vários trechos
SHORT = "Procedimento novo: reinicie a impressora e envie a página de teste."


def _ids_of(doc_id: str) -> list[str]:
    with sql_engine().connect() as conn:
        cid = collection_id(conn)
        return [
            r[0]
            for r in conn.execute(
                text(
                    "SELECT id FROM langchain_pg_embedding "
                    "WHERE collection_id = CAST(:cid AS uuid) AND cmetadata->>'doc_id' = :d ORDER BY id"
                ),
                {"cid": cid, "d": doc_id},
            )
        ]


def test_reingestao_menor_remove_trechos_orfaos(isolated_collection):  # CA-13
    ensure_lexical_schema()
    assert ingest_document("impressora", "Impressora", "HARDWARE", LONG, PUBLIC) >= 3
    assert len(_ids_of("impressora")) >= 3

    assert ingest_document("impressora", "Impressora", "HARDWARE", SHORT, PUBLIC) == 1
    assert _ids_of("impressora") == [_cid("impressora", 0)]

    # termo que só existia na versão antiga não é encontrado por nenhuma das buscas
    q = "ZEBRA-ANTIGA calibração manual"
    qvec = embeddings().embed_query(q)
    assert lexical_search(q, qvec, {}, 10, ["public"]) == []
    vec = isolated_collection.similarity_search_by_vector(qvec, k=10)
    assert all("ZEBRA-ANTIGA" not in d.page_content for d in vec)


def test_reingestao_nao_toca_outros_documentos(isolated_collection):
    ensure_lexical_schema()
    isolated_collection.add_documents(
        [Document(page_content="Outro documento", metadata={"doc_id": "outro"})], ids=["outro:0"]
    )
    ingest_document("impressora", "Impressora", "HARDWARE", LONG, PUBLIC)
    ingest_document("impressora", "Impressora", "HARDWARE", SHORT, PUBLIC)
    assert _ids_of("outro") == ["outro:0"]


def test_reingestao_nao_toca_outras_colecoes(isolated_collection, monkeypatch):
    from app.config import settings
    from app.rag import store

    ensure_lexical_schema()
    ingest_document("impressora", "Impressora", "HARDWARE", LONG, PUBLIC)
    before = len(_ids_of("impressora"))

    original = settings.kb_collection
    monkeypatch.setattr(settings, "kb_collection", original + "_b")
    store.vector_store.cache_clear()
    try:
        ingest_document("impressora", "Impressora", "HARDWARE", SHORT, PUBLIC)
        assert _ids_of("impressora") == [_cid("impressora", 0)]
    finally:
        store.vector_store().delete_collection()
        monkeypatch.setattr(settings, "kb_collection", original)
        store.vector_store.cache_clear()
    assert len(_ids_of("impressora")) == before


def _cid(doc_id: str, i: int) -> str:
    from app.config import settings

    return f"{settings.collection_name}:{doc_id}:{i}"


def test_mesmo_doc_em_duas_colecoes_gera_linhas_independentes(isolated_collection, monkeypatch):  # R8
    from app.config import settings
    from app.rag import store

    ensure_lexical_schema()
    ingest_document("vpn", "VPN", "REDE_VPN", "Conteúdo da coleção A", PUBLIC)
    original = settings.kb_collection
    monkeypatch.setattr(settings, "kb_collection", original + "_b")
    store.vector_store.cache_clear()
    try:
        ingest_document("vpn", "VPN", "REDE_VPN", "Conteúdo da coleção B", PUBLIC)
        assert _ids_of("vpn") == [_cid("vpn", 0)]
    finally:
        store.vector_store().delete_collection()
        monkeypatch.setattr(settings, "kb_collection", original)
        store.vector_store.cache_clear()
    with sql_engine().connect() as conn:
        doc = conn.execute(text("SELECT document FROM langchain_pg_embedding WHERE id = :i"), {"i": _cid("vpn", 0)})
        assert doc.scalar() == "Conteúdo da coleção A"


def test_reingestao_migra_ids_no_formato_antigo(isolated_collection):
    ensure_lexical_schema()
    isolated_collection.add_documents(
        [Document(page_content="versão antiga", metadata={"doc_id": "legado"})], ids=["legado:0"]
    )
    ingest_document("legado", "Legado", "OUTROS", "versão nova", PUBLIC)
    assert _ids_of("legado") == [_cid("legado", 0)]
