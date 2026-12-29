from app.embeddings import sparse
from app.database.repository import search
from app.observability.tracing import span
from app.observability.privacy import hits

def run(query, filter_, limit):
    with span("sparse-query-embedding",metadata={"model":"Qdrant/bm25"}):
        value = sparse.embed([query], query=True)[0]
    if not value.indices:
        return []
    with span("qdrant-sparse-search",metadata={"limit":limit}) as obs:
        results=search(value,"sparse",filter_,limit)
        obs.update(metadata={"count":len(results)},output=hits(results))
        return results
