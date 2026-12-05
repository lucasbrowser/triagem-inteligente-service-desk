import pytest
from pydantic import ValidationError

from app.config import Settings


def _settings(monkeypatch, **env) -> Settings:
    for key in ("SEARCH_MODE", "RERANK_ENABLED", "FAKE_LLM", "KB_COLLECTION"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return Settings(_env_file=None)


def test_padroes_da_busca(monkeypatch):
    s = _settings(monkeypatch)
    assert s.search_mode == "hybrid"
    assert s.rerank_enabled is False
    assert s.retrieval_candidates == 20
    assert s.rrf_k == 60
    assert s.hybrid_vector_weight == 1.0 and s.hybrid_lexical_weight == 1.0
    assert s.fts_config == "pt_unaccent"
    assert s.rerank_model == "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    assert s.rerank_candidates == 5
    assert s.rerank_max_chars == 512
    assert s.rerank_timeout_ms == 1500


def test_fake_llm_desliga_reordenacao_mesmo_configurada(monkeypatch):
    assert _settings(monkeypatch, FAKE_LLM="true", RERANK_ENABLED="true").rerank_active is False
    assert _settings(monkeypatch, FAKE_LLM="false", RERANK_ENABLED="true").rerank_active is True
    assert _settings(monkeypatch, FAKE_LLM="false", RERANK_ENABLED="false").rerank_active is False


def test_kb_collection_sobrescreve_nome_da_colecao(monkeypatch):
    assert _settings(monkeypatch, FAKE_LLM="true").collection_name == "kb_fake"
    assert _settings(monkeypatch, FAKE_LLM="false").collection_name == "kb"
    assert _settings(monkeypatch, KB_COLLECTION="eval_x").collection_name == "eval_x"


def test_search_mode_invalido(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(monkeypatch, SEARCH_MODE="bm25")


# ---------------------------------------------------------------- spec 002: perfil e segredo (RNF-02, CA-30)
from app.config import check_runtime_secrets  # noqa: E402

SECRET = "s3gr3d0-de-teste-que-nao-pode-vazar"


def _env(monkeypatch, **env) -> Settings:
    for key in ("APP_ENV", "SERVICE_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    return _settings(monkeypatch, **env)


def test_padrao_e_producao_sem_token(monkeypatch):
    s = _env(monkeypatch)
    assert s.app_env == "production"
    assert s.service_token is None


def test_token_nao_aparece_em_repr(monkeypatch):
    s = _env(monkeypatch, SERVICE_TOKEN=SECRET)
    assert SECRET not in repr(s) and SECRET not in str(s.model_dump())
    assert s.service_token.get_secret_value() == SECRET


@pytest.mark.parametrize("token", [None, "", "   ", "dev-service-token-somente-local", "dev-x"])
def test_producao_recusa_token_ausente_ou_de_demonstracao(monkeypatch, token):
    env = {"APP_ENV": "production"}
    if token is not None:
        env["SERVICE_TOKEN"] = token
    with pytest.raises(RuntimeError) as exc:
        check_runtime_secrets(_env(monkeypatch, **env))
    assert "SERVICE_TOKEN" in str(exc.value)
    if token and token.strip():
        assert token not in str(exc.value)  # nunca ecoa o valor


def test_producao_aceita_token_forte(monkeypatch):
    check_runtime_secrets(_env(monkeypatch, APP_ENV="production", SERVICE_TOKEN=SECRET))


@pytest.mark.parametrize("token", [None, "dev-service-token-somente-local"])
def test_local_aceita_token_de_demonstracao_ou_ausente(monkeypatch, token):
    env = {"APP_ENV": "local"}
    if token:
        env["SERVICE_TOKEN"] = token
    check_runtime_secrets(_env(monkeypatch, **env))


def test_app_env_invalido(monkeypatch):
    with pytest.raises(ValidationError):
        _env(monkeypatch, APP_ENV="dev")
