"""Reordenação refinada local (cross-encoder), opcional, com tempo limite e degradação.

Nenhum texto sai do serviço: o modelo roda em CPU via fastembed/ONNX (dependência opcional,
requirements-rerank.txt). Qualquer falha mantém a ordem recebida (RF-06).
"""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from functools import lru_cache
from typing import Literal, Protocol

log = logging.getLogger("triagem.rag")

RerankStatus = Literal["off", "ok", "timeout", "error"]


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


class FastEmbedReranker:
    """Carrega o modelo só no primeiro uso; construir não importa fastembed."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is None:
                from fastembed.rerank.cross_encoder import TextCrossEncoder

                _register_if_custom(TextCrossEncoder, self.model_name)
                self._model = TextCrossEncoder(model_name=self.model_name)
        return self._model

    def score(self, query: str, texts: list[str]) -> list[float]:
        return [float(s) for s in self._load().rerank(query, texts)]


def _register_if_custom(cross_encoder_cls, model_name: str) -> None:
    """Modelos fora da lista nativa do fastembed (ex.: mmarco multilíngue) usam o ONNX do repositório HF."""
    if any(m["model"] == model_name for m in cross_encoder_cls.list_supported_models()):
        return
    from fastembed.common.model_description import ModelSource

    cross_encoder_cls.add_custom_model(
        model=model_name,
        sources=ModelSource(hf=model_name),
        model_file="onnx/model.onnx",
        description="cross-encoder registrado pelo triagem (RERANK_MODEL)",
        license="ver repositório do modelo",
        size_in_gb=0.5,
    )


@lru_cache
def get_reranker(model_name: str) -> Reranker:
    return FastEmbedReranker(model_name)


def apply_rerank(
    query: str,
    items: list[dict],
    reranker: Reranker | None,
    *,
    enabled: bool,
    top_m: int,
    timeout_ms: int,
    max_chars: int | None = None,
) -> tuple[list[dict], RerankStatus]:
    """Reordena os `top_m` primeiros itens por relevância; o restante mantém a posição."""
    if not enabled or reranker is None:
        return items, "off"
    if not items:
        return items, "ok"

    head, tail = items[:top_m], items[top_m:]
    # Thread descartável: se estourar o tempo, é abandonada e o resultado ignorado.
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="rerank")
    try:
        future = pool.submit(reranker.score, query, [i["content"][:max_chars] for i in head])
        scores = future.result(timeout=timeout_ms / 1000)
        if len(scores) != len(head):
            raise ValueError(f"reranker devolveu {len(scores)} scores para {len(head)} itens")
    except FutureTimeout:
        log.warning("reordenação excedeu %d ms; mantendo ordem da fusão", timeout_ms)
        return items, "timeout"
    except Exception as exc:  # noqa: BLE001 - qualquer falha degrada (RF-06)
        log.warning("reordenação falhou (%s); mantendo ordem da fusão", type(exc).__name__)
        return items, "error"
    finally:
        pool.shutdown(wait=False)

    order = sorted(range(len(head)), key=lambda i: (-scores[i], i))
    return [head[i] for i in order] + tail, "ok"


def warmup(reranker: Reranker) -> None:
    """Carrega o modelo antes do primeiro chamado (senão a 1ª triagem estoura o tempo limite)."""
    try:
        reranker.score("aquecimento", ["aquecimento"])
        log.info("reordenação: modelo carregado")
    except Exception as exc:  # noqa: BLE001 - sem modelo, as triagens degradam (RF-06)
        log.warning("aquecimento da reordenação falhou (%s)", type(exc).__name__)
