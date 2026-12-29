from time import perf_counter
from app.core.config import settings
from app.schemas.response import ChatResult
from app.generation.generator import generate
from app.retrieval.pipeline import retrieve
from app.observability.tracing import span,capture
from app.observability.privacy import content,hits

from app.guardrails import service as safety

def cost(usage):
    s=settings()
    fields={"input":s.input_price_per_million,"output":s.output_price_per_million,"embedding":s.embedding_price_per_million}
    if any(usage.get(k,0)>0 and v is None for k,v in fields.items()):
        return None
    return sum(usage.get(k,0)*(v or 0)/1_000_000 for k,v in fields.items())

def chat(query, config):
    start=perf_counter()
    result=retrieve(query,config)
    tick=perf_counter()
    with span("generation-pipeline") as generation:
        answer,citations,insufficient,usage,warnings=generate(query.question,result.rewritten_query,query.history,result.context)
        if not insufficient:
            safety.screen_output(answer,result.context)
        generation.update(output={"answer":content(answer),"citations":hits(citations),"insufficient_evidence":insufficient})
    result.latency_ms["generation"]=round((perf_counter()-tick)*1000,2)
    result.latency_ms["total"]=round((perf_counter()-start)*1000,2)
    for k,v in usage.items():
        result.token_usage[k]=result.token_usage.get(k,0)+v
    result.warnings.extend(warnings)
    result.estimated_cost_usd=cost(result.token_usage)
    with span("response-construction"):
        response=ChatResult(**result.model_dump(),answer=answer,citations=citations,insufficient_evidence=insufficient)
    capture(answer=answer,citations=citations,insufficient=insufficient)
    return response
