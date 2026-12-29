"""Run repeatable live experiments and emit scores to Langfuse; no local content export."""
import argparse,math,resource
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from app.core.config import settings,RetrievalConfig
from app.schemas.query import Query
from app.services.rag_service import chat
from app.evaluation.datasets import load
from app.evaluation.online import evaluate
from app.observability.tracing import operation,score
from app.observability.results import record
from app.observability.client import get_client,flush
from app.core.cache import invalidate

def percentile(values,p):
    if not values:return None
    return sorted(values)[max(0,math.ceil(p*len(values))-1)]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--suite",choices=["sample","complex","phase4"],default="complex")
    p.add_argument("--limit",type=int,default=10)
    p.add_argument("--repeat",type=int,default=2)
    p.add_argument("--workers",type=int,choices=[1,2,4],default=1)
    p.add_argument("--profile",choices=["phase3-like","phase4","rewrite-only","parallel-only","cache-only","structured-only"],default="phase4")
    p.add_argument("--judge",action="store_true")
    p.add_argument("--rerank",action="store_true")
    a=p.parse_args()
    if not get_client():raise RuntimeError("Configure Langfuse and OpenAI before benchmark")
    if a.limit<1 or a.repeat<1:p.error("limit/repeat must be positive")
    s=settings()
    s.guardrails_reuse_checks=a.profile=="phase4"
    s.skip_unchanged_derived=a.profile=="phase4"
    s.conditional_rewrite=a.profile in ("phase4","rewrite-only")
    s.parallel_hybrid=a.profile in ("phase4","parallel-only")
    s.structured_enabled=a.profile in ("phase4","structured-only")
    if a.profile not in ("phase4","cache-only"):s.embedding_cache_size=0
    items=load(a.suite)[:a.limit]
    config=RetrievalConfig(rerank=a.rerank)
    samples=[]
    def run(item,submitted,iteration):
        queued=(perf_counter()-submitted)*1000
        req=Query(question=item.question,history=item.history,config=config)
        start=perf_counter()
        with operation("enterprise-rag-query","benchmark",{"profile":a.profile,"category":item.category,"golden_id":item.id,"iteration":iteration,"workers":a.workers}) as trace:
            try:
                result=chat(req,config)
                wall=(perf_counter()-start)*1000
                record(req,result,config)
                score(trace.trace_id,"request_latency_ms",wall)
                score(trace.trace_id,"benchmark_queue_ms",queued)
                score(trace.trace_id,"request_success",1)
                details=dict(trace.details)
            except Exception:
                score(trace.trace_id,"request_success",0)
                return None
        # Judge outside latency and request trace. Benchmark throughput includes evaluation.
        values=evaluate(req,result,details,trace.trace_id,item,a.judge)
        return (wall,values.get("answer_correctness"),values.get("false_insufficient_data"))
    invalidate()
    for iteration in range(a.repeat):
        with ThreadPoolExecutor(max_workers=a.workers) as pool:
            futures=[pool.submit(run,i,perf_counter(),iteration) for i in items]
            values=[f.result() for f in futures]
        samples.extend(values)
        valid=[v[0] for v in values if v]
        with operation("enterprise-rag-benchmark-summary","benchmark",{"profile":a.profile,"iteration":iteration,"cache":"initial" if iteration==0 else "warm","workers":a.workers,"attempted":len(values),"completed":len(valid)}) as t:
            for key,pct in (("p50",.5),("p95",.95),("p99",.99)):
                score(t.trace_id,key+"_latency_ms",percentile(valid,pct))
            score(t.trace_id,"benchmark_error_rate",(len(values)-len(valid))/len(values))
            score(t.trace_id,"process_peak_rss_kib",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            score(t.trace_id,"process_cpu_seconds",resource.getrusage(resource.RUSAGE_SELF).ru_utime+resource.getrusage(resource.RUSAGE_SELF).ru_stime)
            for idx,name in [(1,"answer_correctness"),(2,"false_insufficient_data")]:
                measured=[x[idx] for x in values if x and x[idx] is not None]
                if measured:score(t.trace_id,name,sum(measured)/len(measured),comment=f"n={len(measured)}")
    flush()
    print(f"Benchmark exported to Langfuse: {len(samples)} attempted, {sum(v is not None for v in samples)} completed.")

if __name__=="__main__":main()
