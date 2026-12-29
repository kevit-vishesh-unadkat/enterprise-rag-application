from functools import lru_cache
from app.core.config import settings

@lru_cache
def model():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(settings().reranker_model, max_length=512)

def rerank(query, hits):
    if not hits:
        return []
    ordered = [h.model_copy(deep=True) for h in hits]
    scores = model().predict([(query,h.content) for h in ordered], batch_size=16)
    for h,score in zip(ordered,scores,strict=True):
        h.rerank_score = float(score)
    ordered.sort(key=lambda h:-h.rerank_score)
    for i,h in enumerate(ordered,1):
        h.rerank_rank=i
    return ordered
