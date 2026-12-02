"""Fixtures dos testes de integração (exigem Postgres com pgvector em DATABASE_URL).

Rode com:  pytest -m db
"""
import uuid

import pytest

from app.config import settings
from app.rag import store


@pytest.fixture
def isolated_collection(monkeypatch):
    """Coleção exclusiva do teste (KB_COLLECTION=test_<uuid>), apagada no teardown.

    Devolve o PGVector da aplicação (`store.vector_store()`) já apontando para a coleção.
    """
    monkeypatch.setattr(settings, "fake_llm", True)
    monkeypatch.setattr(settings, "kb_collection", f"test_{uuid.uuid4().hex[:12]}")
    store.vector_store.cache_clear()
    vs = store.vector_store()
    try:
        yield vs
    finally:
        vs.delete_collection()
        store.vector_store.cache_clear()
