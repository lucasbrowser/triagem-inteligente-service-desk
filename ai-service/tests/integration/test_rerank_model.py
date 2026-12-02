"""Reranker real (fastembed + modelo baixado). Rode com:  pytest -m rerank"""
import pytest

from app.config import settings

pytestmark = pytest.mark.rerank
pytest.importorskip("fastembed")


def test_trecho_relevante_em_portugues_recebe_score_maior():
    from app.rag.rerank import FastEmbedReranker

    reranker = FastEmbedReranker(settings.rerank_model)
    query = "não consigo entrar na VPN, dá erro de autenticação"
    relevant = "Quando a VPN exibir erro de autenticação, verifique se a senha de rede expirou."
    irrelevant = "Para trocar o toner da impressora, abra a tampa frontal e retire o cartucho."
    s_rel, s_irr = reranker.score(query, [relevant, irrelevant])
    assert s_rel > s_irr
