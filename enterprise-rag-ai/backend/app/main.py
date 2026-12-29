from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.api import documents,retrieval,chat,settings as settings_api
from app.core.config import settings
from app.services.document_service import recover
from app.core.logging import logger
from app.observability.middleware import TraceMiddleware
from app.observability.client import flush
from app.evaluation.online import shutdown

@asynccontextmanager
async def lifespan(app):
    recover()
    try:
        yield
    finally:
        shutdown()
        flush()

app=FastAPI(title="EnterpriseRAG AI",version="0.1.0",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=[settings().cors_origin,"http://127.0.0.1:5173"],
                   allow_methods=["GET","POST","PATCH","DELETE"],allow_headers=["*"])
app.add_middleware(TraceMiddleware)
for module in (documents,retrieval,chat,settings_api):
    app.include_router(module.router,prefix="/api")

@app.get("/api/health")
def health():
    from app.database.qdrant_client import db
    try:
        db().get_collections()
        qdrant="connected"
    except Exception:
        qdrant="unavailable"
    return {"status":"ok" if qdrant=="connected" and settings().openai_api_key else "degraded",
            "qdrant":qdrant,"openai_key_configured":bool(settings().openai_api_key)}

@app.exception_handler(Exception)
async def handle_error(request: Request, exc: Exception):
    logger.error("Request failed: %s",type(exc).__name__)
    return JSONResponse(status_code=503,content={"detail":"Operation failed. Verify Qdrant, OpenAI credentials, dependencies and server logs."})
