from functools import lru_cache
from app.core.config import settings
from app.observability.tracing import provider_call,request_hook

@lru_cache
def client():
    from openai import OpenAI, DefaultHttpxClient
    if not settings().openai_api_key:
        raise ValueError("Set OPENAI_API_KEY in backend/.env")
    return OpenAI(api_key=settings().openai_api_key, timeout=60, max_retries=2, http_client=DefaultHttpxClient(event_hooks={"request":[request_hook]}))

def embed(texts):
    from app.observability.tracing import current
    s = settings()
    vectors, tokens = [], 0
    for start in range(0, len(texts), s.embedding_batch_size):
        batch=texts[start:start+s.embedding_batch_size]
        name="dense-document-embedding" if current() and current().kind=="ingestion" else "dense-query-embedding"
        res = provider_call(name,"embedding",s.embedding_model,lambda:client().embeddings.create(model=s.embedding_model, dimensions=s.embedding_dimensions,input=batch),input=batch)
        vectors.extend(x.embedding for x in sorted(res.data, key=lambda x:x.index))
        tokens += res.usage.total_tokens
    return vectors, tokens
