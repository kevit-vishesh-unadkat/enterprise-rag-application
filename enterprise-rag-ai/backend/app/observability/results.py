from .tracing import current,score,config_metadata
from .privacy import content,hits

def record(request,result,config):
    r=current()
    if not r:return
    try:
        r.root.trace(input=content({"question":request.question,"history":[m.model_dump() for m in request.history]}),
                     output=content({"answer":getattr(result,"answer",None)}),
                     tags=[r.kind,config.mode,"rerank-on" if config.rerank else "rerank-off"],
                     metadata=config_metadata(config))
        retrieved=len(result.retrieved)
        r.root.update(output={"original_query":content(request.question),"rewritten_query":content(result.rewritten_query),
            "retrieved":hits(result.retrieved),"supplied":hits(result.context),"cited":hits(getattr(result,"citations",[])),
            "applied_filters":content(result.filters.model_dump(exclude_none=True)),
            "answer":content(getattr(result,"answer",None))},metadata={"retrieved_count":retrieved,"context_count":len(result.context),
            "context_tokens":r.details.get("context_tokens"),"zero_result":int(not retrieved),
            "insufficient_evidence":getattr(result,"insufficient_evidence",None)})
        score(r.trace_id,"zero_result",int(not retrieved))
        if hasattr(result,"insufficient_evidence"):score(r.trace_id,"abstained",int(result.insufficient_evidence))
    except Exception:
        pass
