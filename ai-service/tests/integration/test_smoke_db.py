import pytest
from langchain_core.documents import Document

pytestmark = pytest.mark.db


def test_conecta_e_cria_colecao_isolada(isolated_collection):
    isolated_collection.add_documents(
        [Document(page_content="VPN não conecta", metadata={"doc_id": "d1"})], ids=["d1:0"]
    )
    found = isolated_collection.similarity_search("VPN não conecta", k=1)
    assert [d.metadata["doc_id"] for d in found] == ["d1"]
