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

    @property
    def sqlalchemy_url(self) -> str:
        return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)

    @property
    def collection_name(self) -> str:
        # Embeddings falsos e reais têm dimensões diferentes: coleções separadas.
        return "kb_fake" if self.fake_llm else "kb"


settings = Settings()
