from time import perf_counter
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from threading import BoundedSemaphore
from app.retrieval.query_router import rewrite_reason
from app.retrieval.structured_search import retrieve_structured
_pool=ThreadPoolExecutor(max_workers=4,thread_name_prefix="hybrid")
_slots=BoundedSemaphore(4)
def parallel_branches(query,db_filter,k):
    def run(fn):
        t=perf_counter()
        result=fn(query,db_filter,k)
        return result,round((perf_counter()-t)*1000,2)
    if not _slots.acquire(blocking=False):
        return run(dense_search.run),run(sparse_search.run)
    try:
        f=_pool.submit(copy_context().run,run,dense_search.run)
        try:
            sparse=run(sparse_search.run)
        finally:
            dense=f.result()
        return dense,sparse
    finally:_slots.release()

from app.core.config import settings
from app.schemas.response import SearchResult
from app.schemas.query import Filters
from app.services.document_service import list_docs
from app.retrieval import dense_search, sparse_search, hybrid_search, reranker
from app.retrieval.metadata_filter import explicit_filters, merge, qdrant_filter
from app.retrieval.query_rewriter import rewrite
from app.generation.context_builder import build
from app.ingestion.chunker import token_count
from app.observability.tracing import span,capture,fallback,current,config_metadata
from app.observability.privacy import content,hits

from app.guardrails import service as safety

def retrieve(request, config, _recovery=False):
    from app.services.rag_service import cost
    start=perf_counter()
    timing, usage, warnings={}, {}, []
    safety.screen_input(request)
    if settings().adaptive_top_k and request.config is None and config.top_k==20:
        reason=rewrite_reason(request.question,request.history,{})
        new_k=max(config.final_top_n,20 if reason else 10)
        config=config.model_copy(update={"top_k":new_k})
    query=request.question
    keywords=[]
    detected=Filters()
    with span("query-analysis",metadata=config_metadata(config),input=request.model_dump()) as analysis:
        tick=perf_counter()
        explicit=explicit_filters(request.question)
        reason=rewrite_reason(query,request.history,explicit.model_dump(exclude_none=True))
        should_rewrite=(config.rewrite or config.metadata_filtering) and (_recovery or not settings().conditional_rewrite or reason is not None)
        with span("rewrite-decision") as decision:
            decision.update(metadata={"executed":should_rewrite,"reason":reason or "self-contained","enabled":config.rewrite or config.metadata_filtering})
        capture(rewrite_executed=should_rewrite)
        if should_rewrite:
            try:
                # Rewrite and inferred filter extraction are one actual LLM call.
                rewritten, keywords, detected, usage = rewrite(query,request.history,config.metadata_filtering)
                if config.rewrite:
                    query=rewritten
            except Exception as exc:
                fallback("query-rewriting",exc)
                warnings.append("Query rewrite/filter extraction failed; original query retained")
        timing["rewrite"]=round((perf_counter()-tick)*1000,2)
        with span("metadata-extraction-and-validation",metadata={"llm_shared_with_rewrite":True}) as fs:
            explicit=explicit_filters(request.question)
            from fastapi import HTTPException
            for key,val in explicit.model_dump(exclude_none=True).items():
                manual=getattr(request.filters,key)
                if manual is not None and manual != val:
                    raise HTTPException(422, f"Conflicting manual and explicit filter: {key}")
            filters=merge(merge(detected,explicit),request.filters)
            tick=perf_counter()
            docs=[d for d in list_docs() if d.status=="ready"]
            ready=[d.document_id for d in docs]
            db_filter=qdrant_filter(filters,ready) if ready else None
            timing["metadata_filter"]=round((perf_counter()-tick)*1000,2)
            fs.update(metadata={"inferred_count":len(detected.model_dump(exclude_none=True)),
                "explicit_count":len(explicit.model_dump(exclude_none=True)),"manual_count":len(request.filters.model_dump(exclude_none=True)),
                "applied_count":len(filters.model_dump(exclude_none=True)),"ready_count":len(ready)})
    # No second remote injection call for an unchanged, already screened input
    # unless a new keyword/filter/query was introduced.
    if not settings().skip_unchanged_derived or query!=request.question or keywords or filters.model_dump(exclude_none=True)!=(request.filters.model_dump(exclude_none=True)):
        safety.screen_derived(query,keywords,filters)
    structured,structured_usage,exclusive=retrieve_structured(request.question if not request.history else query,docs,filters)
    for key,value in structured_usage.items():usage[key]=usage.get(key,0)+value
    if exclusive and not structured:warnings.append("Structured request needs an unambiguous, complete dataset and supported operation")
    if not structured and not exclusive:capture(structured_route="semantic")

    with span("retrieval-pipeline",metadata={"strategy":config.mode,"top_k":config.top_k}) as pipeline:
        dense,sparse=[],[]
        retrieved=[]
        if not exclusive:
            # This wall-clock span includes branches and fusion, not the sum of timings.
            with span("hybrid-search" if config.mode=="hybrid" else "single-branch-search") as branch:
                if ready and not exclusive and settings().parallel_hybrid and config.mode=="hybrid":
                    (dense_result,timing["dense"]),(sparse,timing["sparse"])=parallel_branches(query,db_filter,config.top_k)
                    dense,tokens=dense_result
                    usage["embedding"]=tokens
                elif ready and not exclusive:
                    if config.mode in ("dense","hybrid"):
                        tick=perf_counter()
                        dense,tokens=dense_search.run(query,db_filter,config.top_k)
                        usage["embedding"]=tokens
                        timing["dense"]=round((perf_counter()-tick)*1000,2)
                    if config.mode in ("sparse","hybrid"):
                        tick=perf_counter()
                        sparse=sparse_search.run(query,db_filter,config.top_k)
                        timing["sparse"]=round((perf_counter()-tick)*1000,2)
                tick=perf_counter()
                if config.mode=="hybrid":
                    with span("hybrid-rrf-fusion") as fusion:
                        retrieved=hybrid_search.fuse(dense,sparse,config.top_k)
                        fusion.update(output=hits(retrieved))
                else:
                    retrieved=dense if config.mode=="dense" else sparse
                    for i,h in enumerate(retrieved,1):
                        h.retrieval_rank=i
                        h.retrieval_score=h.dense_score if config.mode=="dense" else h.sparse_score
                timing["fusion"]=round((perf_counter()-tick)*1000,2)
                branch.update(metadata={"dense_count":len(dense),"sparse_count":len(sparse),"retrieved_count":len(retrieved)})
        if structured:
            # Exact evidence first; preserve semantic scores and deduplicate IDs.
            ids={h.chunk_id for h in structured}
            semantic={h.chunk_id:h for h in retrieved}
            retrieved=[semantic.get(h.chunk_id,h) for h in structured]+[h for h in retrieved if h.chunk_id not in ids]
            retrieved=retrieved[:config.top_k]
        tick=perf_counter()
        safety.screen_candidates(retrieved)
        ranked=retrieved
        rerank_applied=False
        if config.rerank and retrieved and not exclusive:
            try:
                with span("cross-encoder-reranking",metadata={"model":settings().reranker_model}) as rrspan:
                    if structured:
                        exact={h.chunk_id for h in structured}
                        ranked=[h for h in retrieved if h.chunk_id in exact]+reranker.rerank(query,[h for h in retrieved if h.chunk_id not in exact])
                    else:ranked=reranker.rerank(query,retrieved)
                    rr={h.chunk_id:h for h in ranked}
                    retrieved=[rr[h.chunk_id] for h in retrieved]
                    rrspan.update(output=hits(ranked))
                    rerank_applied=True
            except Exception as exc:
                fallback("cross-encoder-reranking",exc)
                warnings.append("Reranker unavailable; original retrieval ranking retained")
        timing["rerank"]=round((perf_counter()-tick)*1000,2)
        pipeline.update(output=hits(retrieved),metadata={"zero_result":int(not retrieved),"retrieved_count":len(retrieved),"rerank_applied":rerank_applied})
    tick=perf_counter()
    with span("context-construction",metadata={"final_top_n":config.final_top_n,"budget":settings().context_token_budget}) as obs:
        context=build(ranked,config.final_top_n,settings().context_token_budget)
        if exclusive and len(context)!=len(structured):
            context=[]
            warnings.append("Complete structured result exceeds context capacity")
        obs.update(output=hits(context),metadata={"context_count":len(context),"context_tokens":sum(token_count(h.content) for h in context)})
    safety.screen_context(context)
    if not context and ready and not exclusive and not should_rewrite and not _recovery and config.rewrite and settings().rewrite_recovery:
        with span("retrieval-recovery") as obs:
            recovered=retrieve(request,config,_recovery=True)
            for k,v in usage.items():recovered.token_usage[k]=recovered.token_usage.get(k,0)+v
            recovered.estimated_cost_usd=cost(recovered.token_usage)
            recovered.latency_ms["total"]=round((perf_counter()-start)*1000,2)
            capture(rewrite_recovery_success=bool(recovered.context))
            obs.update(metadata={"success":bool(recovered.context)})
            return recovered
    timing["context"]=round((perf_counter()-tick)*1000,2)
    timing["total"]=round((perf_counter()-start)*1000,2)
    result=SearchResult(rewritten_query=query,keywords=keywords,filters=filters,retrieved=retrieved,context=context,
                        latency_ms=timing,token_usage=usage,estimated_cost_usd=cost(usage),warnings=warnings)
    capture(retrieved=retrieved,ranked=ranked,context=context,rerank_applied=rerank_applied,
            original_query=request.question,rewritten_query=query,applied_filters=filters.model_dump(exclude_none=True),
            config=config.model_dump(),context_tokens=sum(token_count(h.content) for h in context))
    return result
