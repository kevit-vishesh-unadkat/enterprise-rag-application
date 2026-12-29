from app.core.config import settings
from app.database.qdrant_client import db
from app.database.collection import ensure
from app.embeddings import dense, sparse
from app.schemas.chunk import Hit
from app.observability.tracing import span

def index(chunks):
    from qdrant_client import models as m
    ensure()
    s = settings()
    for start in range(0, len(chunks), s.embedding_batch_size):
        batch = chunks[start:start+s.embedding_batch_size]
        texts = [x.content for x in batch]
        with span("dense-document-embedding-stage",metadata={"batch_count":len(batch)}):
            d, _ = dense.embed(texts)
        with span("sparse-document-embedding",metadata={"batch_count":len(batch)}):
            sv = sparse.embed(texts)
        points = [m.PointStruct(id=x.chunk_id, vector={"dense":v,"sparse":sp}, payload=x.model_dump()) for x,v,sp in zip(batch,d,sv,strict=True)]
        with span("qdrant-upsert",metadata={"point_count":len(points)}):
            db().upsert(s.collection, points=points, wait=True)

def document_filter(id):
    from qdrant_client import models as m
    return m.Filter(must=[m.FieldCondition(key="document_id", match=m.MatchValue(value=id))])

def delete(id):
    from qdrant_client import models as m
    s = settings()
    if db().collection_exists(s.collection):
        db().delete(s.collection, m.FilterSelector(filter=document_filter(id)), wait=True)

def chunks(id):
    s = settings()
    if not db().collection_exists(s.collection):
        return []
    out, offset = [], None
    while True:
        hits, offset = db().scroll(s.collection, scroll_filter=document_filter(id), limit=100,
                                   offset=offset, with_payload=True, with_vectors=False)
        out.extend(x.payload for x in hits)
        if offset is None:
            return out

def search(vector, name, filter_, limit):
    s = settings()
    if not db().collection_exists(s.collection):
        return []
    query = db().query_points(s.collection, query=vector, using=name, query_filter=filter_,
                              limit=limit, with_payload=True).points
    return [Hit(**p.payload, **{f"{name}_rank":i, f"{name}_score":p.score})
            for i,p in enumerate(query,1)]
