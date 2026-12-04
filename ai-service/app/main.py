import logging
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from langgraph.types import Command

from app.auth.service_token import require_service_token
from app.config import check_runtime_secrets, settings
from app.graph.builder import get_graph
from app.rag.ingest import ingest_document
from app.rag.rerank import get_reranker, warmup
from app.rag.schema import ensure_lexical_schema
from app.schemas import KbDocument, ReviewRequest, ReviewResponse
from app.worker import start_worker

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("triagem")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    check_runtime_secrets(settings)  # spec 002 (RNF-02): antes de abrir banco ou fila
    get_graph()  # cria tabelas de checkpoint e valida a conexão
    try:
        ensure_lexical_schema()  # busca híbrida (spec 001); idempotente
    except Exception:
        # Sem o schema, a busca lexical degrada para só vetorial (o serviço continua de pé).
        log.exception("falha ao aplicar o schema lexical; busca por termos indisponível")
    if settings.rerank_active:  # carrega o modelo em segundo plano, sem atrasar o startup
        threading.Thread(
            target=warmup, args=(get_reranker(settings.rerank_model),), name="rerank-warmup", daemon=True
        ).start()
    start_worker()  # em produção, o worker pode virar um processo separado
    yield


app = FastAPI(title="Triagem AI Service", lifespan=lifespan)

# Documentação interativa e esquema: ajuda de desenvolvimento, só no ambiente local. Fora dele, a única rota
# aberta é /health (princípio 8; spec 002, RF-20).
_DOC_PATHS = {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}


@app.middleware("http")
async def hide_docs_outside_local(request: Request, call_next):
    if request.url.path in _DOC_PATHS and settings.app_env != "local":
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    return await call_next(request)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/v1/kb/ingest", dependencies=[Depends(require_service_token)])
def kb_ingest(doc: KbDocument):
    chunks = ingest_document(doc.doc_id, doc.title, doc.category, doc.content, doc.parsed_visibility())
    return {"docId": doc.doc_id, "chunks": chunks}


@app.post(
    "/v1/tickets/{ticket_id}/review",
    response_model=ReviewResponse,
    response_model_by_alias=True,
    dependencies=[Depends(require_service_token)],  # spec 002, RF-20
)
def review(ticket_id: str, req: ReviewRequest):
    """Retoma o grafo pausado em human_review com a decisão do atendente."""
    graph = get_graph()
    cfg = {"configurable": {"thread_id": ticket_id}}
    snap = graph.get_state(cfg)
    if not snap.values:
        raise HTTPException(404, "chamado não encontrado")
    if "human_review" not in snap.next:
        raise HTTPException(409, "chamado não está aguardando revisão")
    if req.action == "edit" and not (req.text or "").strip():
        raise HTTPException(422, "texto obrigatório para a ação 'edit'")

    graph.invoke(
        Command(resume={"action": req.action, "text": req.text, "reviewer_id": req.reviewer_id}), cfg
    )
    v = graph.get_state(cfg).values
    return ReviewResponse(ticket_id=ticket_id, status=v["status"], final_reply=v.get("final_reply"))
