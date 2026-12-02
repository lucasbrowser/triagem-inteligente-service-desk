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
    assert s.rerank_candidates == 10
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
