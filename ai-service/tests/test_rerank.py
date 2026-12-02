import builtins
import logging
import time

from app.rag.rerank import FastEmbedReranker, apply_rerank

ITEMS = [{"id": f"c{i}", "content": f"trecho {i}"} for i in range(5)]
QUERY = "segredo do chamado 12345"


class ByScores:
    """Reranker falso: devolve scores fixos por conteúdo."""

    def __init__(self, scores: dict[str, float]):
        self.scores = scores
        self.calls: list[list[str]] = []

    def score(self, query, texts):
        self.calls.append(list(texts))
        return [self.scores.get(t, 0.0) for t in texts]


class Boom:
    def score(self, query, texts):
        raise RuntimeError("modelo indisponível")


class Slow:
    def score(self, query, texts):
        time.sleep(0.5)
        return [1.0] * len(texts)


def _ids(items):
    return [i["id"] for i in items]


def test_desligado_nao_altera_ordem():  # CA-07
    rr = ByScores({"trecho 4": 9.0})
    out, status = apply_rerank(QUERY, ITEMS, rr, enabled=False, top_m=5, timeout_ms=1000)
    assert _ids(out) == _ids(ITEMS) and status == "off"
    assert rr.calls == []


def test_sem_reranker_nao_altera_ordem():
    out, status = apply_rerank(QUERY, ITEMS, None, enabled=True, top_m=5, timeout_ms=1000)
    assert _ids(out) == _ids(ITEMS) and status == "off"


def test_ligado_segue_scores_restrito_aos_candidatos():  # CA-08
    rr = ByScores({"trecho 2": 3.0, "trecho 0": 2.0, "trecho 1": 1.0})
    out, status = apply_rerank(QUERY, ITEMS, rr, enabled=True, top_m=3, timeout_ms=1000)
    assert status == "ok"
    assert _ids(out) == ["c2", "c0", "c1", "c3", "c4"]  # só os 3 primeiros são reordenados
    assert rr.calls == [["trecho 0", "trecho 1", "trecho 2"]]


def test_empate_no_reranker_mantem_ordem_original():
    out, _ = apply_rerank(QUERY, ITEMS, ByScores({}), enabled=True, top_m=5, timeout_ms=1000)
    assert _ids(out) == _ids(ITEMS)


def test_falha_degrada_para_ordem_da_fusao(caplog):  # CA-09
    with caplog.at_level(logging.WARNING, logger="triagem.rag"):
        out, status = apply_rerank(QUERY, ITEMS, Boom(), enabled=True, top_m=5, timeout_ms=1000)
    assert _ids(out) == _ids(ITEMS) and status == "error"
    assert "reordenação" in caplog.text
    assert "12345" not in caplog.text and "segredo" not in caplog.text


def test_timeout_degrada_para_ordem_da_fusao(caplog):  # CA-09
    start = time.perf_counter()
    with caplog.at_level(logging.WARNING, logger="triagem.rag"):
        out, status = apply_rerank(QUERY, ITEMS, Slow(), enabled=True, top_m=5, timeout_ms=50)
    assert time.perf_counter() - start < 0.4  # não espera a thread lenta
    assert _ids(out) == _ids(ITEMS) and status == "timeout"
    assert "reordenação" in caplog.text


def test_quantidade_de_scores_errada_degrada():
    class Wrong:
        def score(self, query, texts):
            return [1.0]

    out, status = apply_rerank(QUERY, ITEMS, Wrong(), enabled=True, top_m=5, timeout_ms=1000)
    assert _ids(out) == _ids(ITEMS) and status == "error"


def test_lista_vazia():
    assert apply_rerank(QUERY, [], ByScores({}), enabled=True, top_m=5, timeout_ms=1000) == ([], "ok")


def test_fastembed_ausente_degrada_sem_quebrar_import(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("fastembed"):
            raise ImportError("fastembed não instalado")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    reranker = FastEmbedReranker("qualquer/modelo")  # construir não importa fastembed
    out, status = apply_rerank(QUERY, ITEMS, reranker, enabled=True, top_m=5, timeout_ms=1000)
    assert _ids(out) == _ids(ITEMS) and status == "error"
