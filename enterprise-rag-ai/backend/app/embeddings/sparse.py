from functools import lru_cache

@lru_cache
def model():
    from fastembed import SparseTextEmbedding
    return SparseTextEmbedding(model_name="Qdrant/bm25")

def embed(texts, query=False):
    from qdrant_client.models import SparseVector
    vectors = model().query_embed(texts) if query else model().embed(texts)
    return [SparseVector(indices=v.indices.tolist(), values=v.values.tolist()) for v in vectors]
