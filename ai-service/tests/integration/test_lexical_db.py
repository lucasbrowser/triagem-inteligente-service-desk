import pytest
from langchain_core.documents import Document
from sqlalchemy import text

from app.rag.lexical import lexical_search
from app.rag.schema import ensure_lexical_schema
from app.rag.store import embeddings, sql_engine

pytestmark = pytest.mark.db

DOCS = {
    "d809": ("Erro 809 ao conectar na VPN: a porta L2TP está bloqueada pelo firewall.", "REDE_VPN", "A"),
    "dvpn": ("A VPN não autentica: verifique sua senha de rede e importe o perfil.", "REDE_VPN", "B"),
    "dout": ("O Outlook não sincroniza a caixa de entrada.", "EMAIL", None),
    "dwifi": ("Para conectar o notebook à rede Wi-Fi corporativa, escolha a rede CORP.", "REDE_VPN", "A"),
}


@pytest.fixture
def kb(isolated_collection):
    ensure_lexical_schema()
    docs, ids = [], []
    for doc_id, (content, category, customer) in DOCS.items():
        meta = {"doc_id": doc_id, "title": doc_id, "category": category, "access_tags": ["public"]}
        if customer:
            meta["customer_id"] = customer
        docs.append(Document(page_content=content, metadata=meta))
        ids.append(f"{doc_id}:0")
    isolated_collection.add_documents(docs, ids=ids)
    return isolated_collection


def _search(query, filters=None, limit=10):
    return lexical_search(query, embeddings().embed_query(query), filters or {}, limit, ["public"])


def _doc_ids(hits):
    return [h.metadata["doc_id"] for h in hits]


def test_codigo_de_erro_vem_em_primeiro(kb):  # CA-01
    assert _doc_ids(_search("Recebo erro 809 na VPN desde ontem"))[0] == "d809"


def test_flexao_conecta_encontra_conectar(kb):  # CA-02
    assert "dwifi" in _doc_ids(_search("o notebook não conecta"))


def test_acento_nao_importa(kb):
    assert "dout" in _doc_ids(_search("sincronizacao do OUTLOOK"))


@pytest.mark.parametrize(
    "query",
    ['"!&|:* <-> ()', "de a o", "", "   ", "!!!", "copo d'água", "a & b | !c", "'); DROP TABLE x; --"],
)
def test_entradas_especiais_nao_quebram(kb, query):  # CA-03, RNF-06
    assert isinstance(_search(query), list)


def test_sem_termos_uteis_devolve_vazio(kb):  # CA-03
    assert _search("de a o") == []
    assert _search('"!&|:* <-> ()') == []


def test_texto_com_sql_e_tratado_como_dado(kb):  # RNF-06
    _search("'); DROP TABLE langchain_pg_embedding; --")
    with sql_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM langchain_pg_embedding")).scalar() >= len(DOCS)


def test_operadores_do_usuario_nao_viram_logica(kb):  # RNF-06
    # "!vpn" não pode virar NEGAÇÃO: os documentos com "vpn" continuam sendo encontrados.
    assert {"d809", "dvpn"} <= set(_doc_ids(_search("!vpn")))


def test_filtro_generico_exclui_outros_valores_e_ausentes(kb):  # CA-11 (ramo lexical)
    hits = _search("rede vpn conectar outlook", filters={"customer_id": "A"})
    assert set(_doc_ids(hits)) == {"d809", "dwifi"}


def test_filtro_por_categoria(kb):
    assert set(_doc_ids(_search("não", filters={"category": "EMAIL"}))) <= {"dout"}
    assert _doc_ids(_search("outlook", filters={"category": "REDE_VPN"})) == []


def test_limite(kb):
    assert len(_search("rede vpn conectar outlook erro", limit=2)) == 2


def test_similaridade_igual_a_do_pgvector(kb):  # RF-14
    query = "erro 809 na VPN"
    qvec = embeddings().embed_query(query)
    lex = {h.id: h.similarity for h in lexical_search(query, qvec, {}, 10, ["public"])}
    vec = {d.id: round(1 - dist, 6) for d, dist in kb.similarity_search_with_score_by_vector(qvec, k=10)}
    assert lex, "a busca lexical deveria encontrar trechos"
    for chunk_id, sim in lex.items():
        assert round(sim, 6) == vec[chunk_id]


def test_colecao_inexistente_devolve_vazio(kb, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "kb_collection", "colecao_que_nao_existe")
    assert _search("vpn") == []
