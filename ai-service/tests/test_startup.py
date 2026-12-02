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
