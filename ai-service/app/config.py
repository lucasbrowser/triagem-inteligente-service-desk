from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ---- Ambiente e segredos (spec 002, RNF-02) ----
    # Padrão SEGURO: "production" recusa subir sem SERVICE_TOKEN forte. O compose local usa "local".
    app_env: Literal["local", "production"] = "production"
    # Credencial que o backend envia nos endpoints internos (/v1/*). Vazio -> esses endpoints negam.
    service_token: SecretStr | None = None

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


DEMO_SECRET_PREFIX = "dev-"


def check_runtime_secrets(s: Settings) -> None:
    """Fora do perfil local, exige segredos reais (CA-30). A mensagem nunca contém o valor."""
    if s.app_env == "local":
        return
    token = s.service_token.get_secret_value().strip() if s.service_token else ""
    if not token or token.startswith(DEMO_SECRET_PREFIX):
        raise RuntimeError(
            "SERVICE_TOKEN ausente ou de demonstração com APP_ENV=production: defina um segredo real "
            "(ou APP_ENV=local, só para desenvolvimento)"
        )


settings = Settings()
