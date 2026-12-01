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
