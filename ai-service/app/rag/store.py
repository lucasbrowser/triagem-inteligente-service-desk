from functools import lru_cache

from app.config import settings


@lru_cache
def embeddings():
    if settings.fake_llm:
        from langchain_core.embeddings import DeterministicFakeEmbedding

        return DeterministicFakeEmbedding(size=256)
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(model=settings.embedding_model)


@lru_cache
def vector_store():
    from langchain_postgres import PGVector

    return PGVector(
        embeddings=embeddings(),
        collection_name=settings.collection_name,
        connection=settings.sqlalchemy_url,
        use_jsonb=True,
    )


@lru_cache
def sql_engine():
    """Engine SQLAlchemy para as consultas próprias (busca lexical, schema, poda)."""
    from sqlalchemy import create_engine

    return create_engine(settings.sqlalchemy_url, pool_pre_ping=True)


def collection_id(conn) -> str | None:
    """UUID da coleção atual (settings.collection_name) ou None se ainda não existir."""
    from sqlalchemy import text

    row = conn.execute(
        text("SELECT uuid FROM langchain_pg_collection WHERE name = :name"),
        {"name": settings.collection_name},
    ).first()
    return str(row[0]) if row else None
