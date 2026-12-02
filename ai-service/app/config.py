from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://triagem:triagem@localhost:5432/triagem"
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"

    fake_llm: bool = True
    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"

    confidence_threshold: float = 0.75
    max_rewrite_attempts: int = 2
    top_k: int = 5

    # ---- Recuperação (spec 001) ----
    search_mode: Literal["vector", "hybrid"] = "hybrid"  # "vector" = comportamento anterior (rollback)
    retrieval_candidates: int = 20  # candidatos por ramo antes da fusão
    rrf_k: int = 60
    hybrid_vector_weight: float = 1.0
    hybrid_lexical_weight: float = 1.0
    fts_config: str = "pt_unaccent"
    kb_collection: str | None = None  # sobrescreve o nome da coleção (avaliação/testes)

    # ---- Reordenação local (desligada por padrão; nunca ativa com FAKE_LLM) ----
    rerank_enabled: bool = False
    rerank_model: str = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"  # multilíngue, leve em CPU
    rerank_candidates: int = 5  # 10 estourou o p95 de 1,5 s na avaliação final (R2)
    rerank_max_chars: int = 512  # truncamento de cada candidato (latência)
    rerank_timeout_ms: int = 1500

    @property
    def sqlalchemy_url(self) -> str:
        return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)

    @property
    def collection_name(self) -> str:
        if self.kb_collection:
            return self.kb_collection
        # Embeddings falsos e reais têm dimensões diferentes: coleções separadas.
        return "kb_fake" if self.fake_llm else "kb"

    @property
    def rerank_active(self) -> bool:
        return self.rerank_enabled and not self.fake_llm


settings = Settings()
