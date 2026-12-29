from app.core.config import settings
from .qdrant_client import db

def ensure():
    from qdrant_client import models as m
    s = settings()
    c = db()
    if not c.collection_exists(s.collection):
        c.create_collection(s.collection,
            vectors_config={"dense":m.VectorParams(size=s.embedding_dimensions, distance=m.Distance.COSINE)},
            sparse_vectors_config={"sparse":m.SparseVectorParams(modifier=m.Modifier.IDF)})
    info = c.get_collection(s.collection)
    existing = info.config.params.vectors
    if not isinstance(existing, dict) or "dense" not in existing or existing["dense"].size != s.embedding_dimensions:
        raise ValueError("Existing Qdrant collection schema is incompatible; use a new COLLECTION or reindex")
    for key in ("document_id","department","category","version","file_name","file_type","section","sheet_name","page_number"):
        if key not in info.payload_schema:
            c.create_payload_index(s.collection, key, m.PayloadSchemaType.INTEGER if key=="page_number" else m.PayloadSchemaType.KEYWORD, wait=True)
