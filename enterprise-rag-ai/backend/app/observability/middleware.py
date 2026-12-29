from uuid import uuid4
from hashlib import sha256
from time import perf_counter
from .tracing import operation,score

class TraceMiddleware:
    """ASGI scope measures until final response body; threadpool contexts propagate."""
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        path=scope.get("path","")
        if scope["type"]!="http" or not (path in ("/api/chat/query","/api/retrieval/search","/api/documents/upload") or path.startswith("/api/documents/") and path.endswith(("/reindex","/retry"))):
            return await self.app(scope,receive,send)
        kind="ingestion" if path.startswith("/api/documents") else "query" if path=="/api/chat/query" else "retrieval"
        name="enterprise-rag-ingestion" if kind=="ingestion" else "enterprise-rag-query" if kind=="query" else "enterprise-rag-retrieval"
        status=500
        with operation(name,kind,{"path":path,"request_id":uuid4().hex}) as run:
            headers=dict(scope.get("headers",[]))
            if headers.get(b"x-session-id"):
                run.root.trace(session_id=sha256(headers[b"x-session-id"]).hexdigest())
            async def traced_send(message):
                nonlocal status
                if message["type"]=="http.response.start":status=message["status"]
                await send(message)
            try:
                await self.app(scope,receive,traced_send)
            finally:
                run.root.update(metadata={"http_status":status,"request_success":int(status<400),"fallback_details":run.details.get("fallbacks",[])})
                if status>=400:run.root.update(level="ERROR",status_message=f"HTTP {status}")
                score(run.trace_id,"request_success",int(status<400))
                score(run.trace_id,"request_error",int(status>=400))
                score(run.trace_id,"request_latency_ms",(perf_counter()-run.start)*1000)
