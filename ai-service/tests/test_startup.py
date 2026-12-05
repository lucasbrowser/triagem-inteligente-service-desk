import asyncio
import logging

from app import main


def test_falha_no_schema_lexical_nao_impede_startup(monkeypatch, caplog):
    started = []
    monkeypatch.setattr(main, "get_graph", lambda: None)
    monkeypatch.setattr(main, "start_worker", lambda: started.append(True))

    def boom():
        raise RuntimeError("permission denied to create extension unaccent")

    monkeypatch.setattr(main, "ensure_lexical_schema", boom)

    async def run():
        async with main.lifespan(main.app):
            pass

    with caplog.at_level(logging.ERROR):
        asyncio.run(run())
    assert started == [True]
    assert "schema lexical" in caplog.text


def test_startup_aplica_schema_lexical(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "get_graph", lambda: None)
    monkeypatch.setattr(main, "start_worker", lambda: None)
    monkeypatch.setattr(main, "ensure_lexical_schema", lambda: calls.append(True))

    async def run():
        async with main.lifespan(main.app):
            pass

    asyncio.run(run())
    assert calls == [True]


def test_startup_aquece_reordenacao_so_quando_ativa(monkeypatch):
    from app.config import settings

    warmed = []
    monkeypatch.setattr(main, "get_graph", lambda: None)
    monkeypatch.setattr(main, "start_worker", lambda: None)
    monkeypatch.setattr(main, "ensure_lexical_schema", lambda: None)
    monkeypatch.setattr(main, "get_reranker", lambda name: name)
    monkeypatch.setattr(main, "warmup", lambda rr: warmed.append(rr))

    async def run():
        async with main.lifespan(main.app):
            pass

    monkeypatch.setattr(settings, "fake_llm", True)
    monkeypatch.setattr(settings, "rerank_enabled", True)
    asyncio.run(run())
    assert warmed == []  # FAKE_LLM: inativa

    monkeypatch.setattr(settings, "fake_llm", False)
    asyncio.run(run())
    for _ in range(50):  # a thread de aquecimento é assíncrona
        if warmed:
            break
        import time

        time.sleep(0.01)
    assert warmed == [settings.rerank_model]


def test_subida_recusada_em_producao_sem_token(monkeypatch):  # spec 002, CA-30
    import pytest

    from app.config import settings

    started = []
    monkeypatch.setattr(main, "get_graph", lambda: started.append("graph"))
    monkeypatch.setattr(main, "start_worker", lambda: started.append("worker"))
    monkeypatch.setattr(main, "ensure_lexical_schema", lambda: None)
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "service_token", None)

    async def run():
        async with main.lifespan(main.app):
            pass

    with pytest.raises(RuntimeError, match="SERVICE_TOKEN"):
        asyncio.run(run())
    assert started == []  # nada sobe antes da validação
