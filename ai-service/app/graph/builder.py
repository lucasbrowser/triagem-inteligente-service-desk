from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from app.config import settings
from app.graph import nodes
from app.graph.state import TicketState


def build_graph(checkpointer):
    g = StateGraph(TicketState)
    for name in (
        "mask_pii", "classify", "retrieve", "grade_docs", "rewrite_query",
        "draft", "verify", "human_review", "escalate", "finish",
    ):
        g.add_node(name, getattr(nodes, name))

    g.add_edge(START, "mask_pii")
    g.add_edge("mask_pii", "classify")
    g.add_edge("classify", "retrieve")
    g.add_edge("retrieve", "grade_docs")
    g.add_conditional_edges("grade_docs", nodes.route_after_grade)
    g.add_edge("rewrite_query", "retrieve")
    g.add_edge("draft", "verify")
    g.add_conditional_edges("verify", nodes.route_after_verify)
    g.add_edge("human_review", "finish")
    g.add_edge("escalate", "finish")
    g.add_edge("finish", END)
    return g.compile(checkpointer=checkpointer)


@lru_cache
def get_graph():
    """Grafo de produção com checkpoints no Postgres (permite pausas longas)."""
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    pool = ConnectionPool(
        conninfo=settings.database_url,
        max_size=10,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    saver = PostgresSaver(pool)
    saver.setup()  # cria as tabelas de checkpoint, se necessário
    return build_graph(saver)
