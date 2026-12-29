from app.embeddings import dense
from app.database.repository import search
from app.observability.tracing import span
from app.observability.privacy import hits

def run(query, filter_, limit):
    from app.core.cache import embeddings
    from app.core.config import settings
    s=settings()
    with span("dense-embedding-stage"):
        with span("cache-lookup") as obs:
            (vectors,tokens),hit=embeddings.get_or_compute(
                (query,s.embedding_model,s.embedding_dimensions,s.collection,s.guardrails_model,s.app_version),
                s.embedding_cache_ttl,s.embedding_cache_size,lambda:dense.embed([query]))
            obs.update(metadata={"cache":"query_embedding","hit":hit,"saved_calls":int(hit)})
            if hit:tokens=0
    with span("qdrant-dense-search",metadata={"limit":limit}) as obs:
        results=search(vectors[0],"dense",filter_,limit)
        obs.update(metadata={"count":len(results)},output=hits(results))
    return results,tokens
