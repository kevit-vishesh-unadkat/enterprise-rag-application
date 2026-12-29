def fuse(dense_hits, sparse_hits, limit, constant=60):
    by_id = {}
    for branch in (dense_hits, sparse_hits):
        for hit in branch:
            if hit.chunk_id not in by_id:
                by_id[hit.chunk_id] = hit.model_copy(deep=True)
            else:
                prev = by_id[hit.chunk_id]
                for field in ("dense_rank","dense_score","sparse_rank","sparse_score"):
                    value = getattr(hit, field)
                    if value is not None:
                        setattr(prev, field, value)
    for hit in by_id.values():
        hit.retrieval_score = sum(1/(constant+r) for r in (hit.dense_rank,hit.sparse_rank) if r is not None)
    ordered = sorted(by_id.values(), key=lambda h: (-h.retrieval_score, h.chunk_id))[:limit]
    for i,h in enumerate(ordered,1):
        h.retrieval_rank = i
    return ordered
