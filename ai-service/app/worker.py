"""Consumidor RabbitMQ: ticket.created -> grafo -> ticket.triaged."""
import logging
import threading
import time

import pika

from app.auth.access import allowed_tags
from app.config import settings
from app.graph.builder import get_graph
from app.schemas import Source, TicketCreated, TicketTriaged

log = logging.getLogger("triagem.worker")

EXCHANGE = "triagem"
DLX = "triagem.dlx"
Q_CREATED = "ticket.created.q"
Q_DEAD = "ticket.created.dead.q"
# Os argumentos da fila devem ser IDÊNTICOS aos declarados no backend Java.
Q_CREATED_ARGS = {"x-dead-letter-exchange": DLX, "x-dead-letter-routing-key": "ticket.created.dead"}


def run_triage(event: TicketCreated) -> TicketTriaged:
    graph = get_graph()
    cfg = {"configurable": {"thread_id": event.ticket_id}}

    # Idempotência: se a mensagem for reentregue, não reprocessa.
    if not graph.get_state(cfg).values:
        graph.invoke(
            {
                "ticket_id": event.ticket_id,
                "text": f"{event.subject}\n\n{event.body}",
                # Permissão da busca: do contexto enviado pelo backend, nunca do texto (spec 002).
                "access_tags": allowed_tags(event.access_context),
            },
            cfg,
        )

    snap = graph.get_state(cfg)
    v = snap.values
    return TicketTriaged(
        ticket_id=event.ticket_id,
        status="AWAITING_REVIEW" if snap.next else "ESCALATED",
        category=v.get("category"),
        priority=v.get("priority"),
        sentiment=v.get("sentiment"),
        suggested_reply=v.get("draft"),
        confidence=v.get("confidence", 0.0),
        sources=[
            Source(doc_id=d["doc_id"], title=d["title"], snippet=d["snippet"], score=d["score"])
            for d in v.get("docs", [])
        ],
    )


def _declare(ch):
    ch.exchange_declare(EXCHANGE, exchange_type="direct", durable=True)
    ch.exchange_declare(DLX, exchange_type="direct", durable=True)
    ch.queue_declare(Q_DEAD, durable=True)
    ch.queue_bind(Q_DEAD, DLX, routing_key="ticket.created.dead")
    ch.queue_declare(Q_CREATED, durable=True, arguments=Q_CREATED_ARGS)
    ch.queue_bind(Q_CREATED, EXCHANGE, routing_key="ticket.created")


def _publish(ch, result: TicketTriaged):
    ch.basic_publish(
        exchange=EXCHANGE,
        routing_key="ticket.triaged",
        body=result.model_dump_json(by_alias=True),
        properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
    )


def _consume():
    params = pika.URLParameters(settings.rabbitmq_url)
    params.heartbeat = 600
    conn = pika.BlockingConnection(params)
    ch = conn.channel()
    _declare(ch)
    ch.basic_qos(prefetch_count=1)

    def on_message(channel, method, _props, body):
        event = None
        try:
            event = TicketCreated.model_validate_json(body)
            _publish(channel, run_triage(event))
            channel.basic_ack(method.delivery_tag)
        except Exception:
            log.exception("falha na triagem; enviando para a DLQ")
            if event is not None:  # falha da IA não pode travar o atendimento
                try:
                    _publish(channel, TicketTriaged(ticket_id=event.ticket_id, status="ESCALATED"))
                except Exception:
                    log.exception("falha ao publicar escalonamento")
            channel.basic_nack(method.delivery_tag, requeue=False)

    ch.basic_consume(queue=Q_CREATED, on_message_callback=on_message)
    log.info("worker aguardando mensagens em %s", Q_CREATED)
    ch.start_consuming()


def _run():
    while True:
        try:
            _consume()
        except Exception:
            log.exception("conexão com RabbitMQ perdida; tentando novamente em 5s")
            time.sleep(5)


def start_worker() -> threading.Thread:
    t = threading.Thread(target=_run, name="triage-worker", daemon=True)
    t.start()
    return t
