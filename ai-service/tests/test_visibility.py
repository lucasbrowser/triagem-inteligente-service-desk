"""Visibilidade declarada e validada na ingestão (spec 002: RF-14, CA-14; plano §2.6)."""
import pytest
from fastapi.testclient import TestClient

from app.rag import ingest
from app.rag.visibility import Visibility, parse_document, parse_visibility

DOC = "# Título\n\nConteúdo."


def fm(*lines: str) -> str:
    return "---\n" + "\n".join(lines) + "\n---\n" + DOC


# ---------------------------------------------------------------- parse_visibility
@pytest.mark.parametrize(
    ("level", "teams", "tags"),
    [
        ("PUBLICO", None, ["public"]),
        ("INTERNO", None, ["internal"]),
        ("INTERNO", [], ["internal"]),
        ("EQUIPE", ["infraestrutura"], ["team:infraestrutura"]),
        ("EQUIPE", ["acessos", "aplicacoes", "acessos"], ["team:acessos", "team:aplicacoes"]),
    ],
)
def test_niveis_validos_e_tags(level, teams, tags):
    vis = parse_visibility(level, teams)
    assert vis.level == level
    assert vis.access_tags == tags


@pytest.mark.parametrize(
    ("level", "teams"),
    [
        (None, None),
        ("", None),
        ("publico", None),  # exato, sem normalizar caixa
        ("PUBLIC", None),
        ("TODOS", None),
        ("EQUIPE", None),
        ("EQUIPE", []),
        ("EQUIPE", ["Infraestrutura"]),
        ("EQUIPE", ["infra estrutura"]),
        ("EQUIPE", ["team:x"]),
        ("EQUIPE", ["ok", "*"]),
        ("PUBLICO", ["infraestrutura"]),  # equipes só fazem sentido em EQUIPE
        ("INTERNO", ["infraestrutura"]),
    ],
    ids=repr,
)
def test_niveis_ou_equipes_invalidos(level, teams):
    with pytest.raises(ValueError):
        parse_visibility(level, teams)


def test_metadados_do_trecho():
    vis = parse_visibility("EQUIPE", ["acessos"])
    assert vis.metadata() == {"visibility": "EQUIPE", "teams": ["acessos"], "access_tags": ["team:acessos"]}
    assert parse_visibility("PUBLICO").metadata() == {
        "visibility": "PUBLICO",
        "teams": [],
        "access_tags": ["public"],
    }


# ---------------------------------------------------------------- front matter
def test_front_matter_minimo():
    vis, body = parse_document(fm("visibility: PUBLICO"))
    assert vis == Visibility("PUBLICO", ())
    assert body == DOC  # o bloco de metadados não é indexado


def test_front_matter_equipes_com_comentario_e_espacos():
    vis, body = parse_document(
        fm("visibility: EQUIPE   # restrito", "teams: infraestrutura ,  acessos")
    )
    assert vis.access_tags == ["team:acessos", "team:infraestrutura"]
    assert body.startswith("# Título")


def test_front_matter_aceita_crlf():
    vis, body = parse_document(fm("visibility: INTERNO").replace("\n", "\r\n"))
    assert vis.level == "INTERNO"
    assert body.startswith("# Título")


@pytest.mark.parametrize(
    "text",
    [
        DOC,  # sem front matter
        "---\nvisibility: PUBLICO\n" + DOC,  # sem fechamento
        fm(),  # vazio
        fm("teams: acessos"),  # sem nível
        fm("visibility: SECRETO"),
        fm("visibility: EQUIPE"),
        fm("visibility: PUBLICO", "visibility: INTERNO"),  # chave repetida
        fm("visibility: PUBLICO", "owner: ana"),  # chave desconhecida
        fm("visibilidade PUBLICO"),  # linha sem ':'
        "\n" + fm("visibility: PUBLICO"),  # front matter tem de ser a 1ª linha
    ],
    ids=["sem", "sem-fechamento", "vazio", "sem-nivel", "nivel-desconhecido", "equipe-sem-equipes",
         "chave-repetida", "chave-desconhecida", "linha-invalida", "nao-e-primeira-linha"],
)
def test_front_matter_invalido(text):
    with pytest.raises(ValueError):
        parse_document(text)


# ---------------------------------------------------------------- ingestão
class _FakeStore:
    def __init__(self):
        self.docs = []

    def add_documents(self, docs, ids):
        self.docs.extend(docs)


@pytest.fixture
def fake_store(monkeypatch):
    store = _FakeStore()
    monkeypatch.setattr(ingest, "vector_store", lambda: store)

    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class _Engine:
        def begin(self):
            return _Conn()

    monkeypatch.setattr(ingest, "sql_engine", lambda: _Engine())
    monkeypatch.setattr(ingest, "collection_id", lambda conn: None)
    return store


def test_ingest_document_grava_visibilidade_nos_metadados(fake_store):
    vis = parse_visibility("EQUIPE", ["infraestrutura"])
    ingest.ingest_document("d1", "Doc", "REDE_VPN", "texto curto", vis)
    md = fake_store.docs[0].metadata
    assert md["visibility"] == "EQUIPE"
    assert md["teams"] == ["infraestrutura"]
    assert md["access_tags"] == ["team:infraestrutura"]
    assert md["doc_id"] == "d1" and md["category"] == "REDE_VPN"


def test_ingest_document_exige_visibilidade(fake_store):
    with pytest.raises(TypeError):
        ingest.ingest_document("d1", "Doc", "REDE_VPN", "texto")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        ingest.ingest_document("d1", "Doc", "REDE_VPN", "texto", "PUBLICO")  # type: ignore[arg-type]
    assert fake_store.docs == []


def test_ingest_folder_valida_tudo_antes_de_indexar(fake_store, tmp_path, monkeypatch):
    monkeypatch.setattr("app.rag.schema.ensure_lexical_schema", lambda: None)
    (tmp_path / "EMAIL").mkdir()
    (tmp_path / "EMAIL" / "a.md").write_text(fm("visibility: PUBLICO"), encoding="utf-8")
    (tmp_path / "EMAIL" / "b.md").write_text(DOC, encoding="utf-8")  # sem nível
    with pytest.raises(ValueError, match="b.md"):
        ingest.ingest_folder(str(tmp_path))
    assert fake_store.docs == []  # nada indexado (CA-14)


def test_ingest_folder_titulo_e_corpo_sem_front_matter(fake_store, tmp_path, monkeypatch):
    monkeypatch.setattr("app.rag.schema.ensure_lexical_schema", lambda: None)
    (tmp_path / "EMAIL").mkdir()
    (tmp_path / "EMAIL" / "a.md").write_text(fm("visibility: INTERNO"), encoding="utf-8")
    assert ingest.ingest_folder(str(tmp_path)) == 1
    doc = fake_store.docs[0]
    assert doc.metadata["title"] == "Título"
    assert doc.metadata["access_tags"] == ["internal"]
    assert "visibility" not in doc.page_content


# ---------------------------------------------------------------- API (C6)
@pytest.fixture
def client(monkeypatch):
    from app import main

    calls = []
    monkeypatch.setattr(main, "ingest_document", lambda *a, **k: calls.append((a, k)) or 1)
    c = TestClient(main.app)  # sem lifespan: não abre banco nem fila
    c.calls = calls
    return c


BASE = {"docId": "d1", "title": "Doc", "category": "EMAIL", "content": "texto"}


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"visibility": "SECRETO"},
        {"visibility": "EQUIPE"},
        {"visibility": "EQUIPE", "teams": []},
        {"visibility": "EQUIPE", "teams": ["Infra"]},
        {"visibility": "PUBLICO", "teams": ["acessos"]},
    ],
    ids=repr,
)
def test_api_rejeita_visibilidade_invalida(client, service_headers, extra):
    r = client.post("/v1/kb/ingest", json={**BASE, **extra}, headers=service_headers)
    assert r.status_code == 422
    assert client.calls == []


def test_api_aceita_visibilidade_valida(client, service_headers):
    r = client.post(
        "/v1/kb/ingest",
        json={**BASE, "visibility": "EQUIPE", "teams": ["acessos"]},
        headers=service_headers,
    )
    assert r.status_code == 200, r.text
    (args, _kwargs), = client.calls
    assert args[4] == Visibility("EQUIPE", ("acessos",))
