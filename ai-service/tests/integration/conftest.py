"""Fixtures dos testes de integração (exigem Postgres com pgvector em DATABASE_URL).

Rode com:  pytest -m db
"""
import uuid

import pytest

from app.config import settings


@pytest.fixture
def isolated_collection():
    """Coleção PGVector exclusiva do teste, apagada no teardown."""
    from langchain_postgres import PGVector

    from app.rag.store import embeddings

    name = f"test_{uuid.uuid4().hex[:12]}"
    store = PGVector(
        embeddings=embeddings(),
        collection_name=name,
        connection=settings.sqlalchemy_url,
        use_jsonb=True,
    )
    try:
        yield store
    finally:
        store.delete_collection()
