import random
from time import perf_counter
from threading import Lock,BoundedSemaphore
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from app.core.config import settings
from app.core.logging import logger
from app.observability.tracing import operation,score,current,span
from app.observability.privacy import content
from .pipeline_metrics import deterministic
from .generation_metrics import scores
from .judge import judge,VERSION

_lock=Lock(); _executor=None; _slots=None

def evaluate(request,result,details,trace_id,golden=None,use_judge=True):
    from opentelemetry.context import Context,attach,detach
    token=attach(Context())
    try:return _evaluate(request,result,details,trace_id,golden,use_judge)
    finally:detach(token)

def _evaluate(request,result,details,trace_id,golden=None,use_judge=True):
    """Separate evaluator trace, linked to source via metadata and scores. No answer mutation."""
    values={}
    expected="citation_validity metadata_filter_compliance precision_at_k recall_at_k hit_rate_at_k mrr ndcg_at_k context_precision context_recall faithfulness hallucination_rate answer_relevancy context_relevance answer_correctness answer_completeness numerical_accuracy citation_correctness citation_completeness source_metadata_accuracy query_rewrite_accuracy metadata_filter_accuracy ambiguity_resolution_accuracy multi_hop_evidence_coverage table_answer_accuracy ocr_answer_accuracy no_answer_accuracy version_conflict_resolution_accuracy".split()
    with operation("enterprise-rag-evaluation","evaluation",{"source_trace_id":trace_id,"method":"offline" if golden else "online","evaluator_version":VERSION}) as run:
        try:
            with span("deterministic-evaluation",as_type="evaluator"):
                values=deterministic(request,result,details,golden)
            rationale="Deterministic source/ID/filter checks; closed-world reference selectors for ranking."
            if use_judge:
                try:
                    with span("llm-judge",as_type="evaluator"):
                        j=judge(request,result,details,golden)
                        judged=scores(j,golden,details)
                        values.update({k:v for k,v in judged.items() if v is not None and values.get(k) is None})
                        rationale=j.rationale if settings().trace_content_enabled else "LLM rationale withheld by privacy configuration"
                except Exception as exc:
                    logger.warning("Evaluation judge failed: %s",type(exc).__name__)
                    run.root.update(level="WARNING",metadata={"judge_error":type(exc).__name__})
            for k in expected:values.setdefault(k,None)
            for k,v in values.items():
                score(trace_id,k,v,comment=f"{VERSION}; {'reference-selector' if k in ('mrr','precision_at_k','recall_at_k','ndcg_at_k','context_precision','context_recall') else 'deterministic or rubric'}; {rationale}")
            run.root.update(metadata={"available_scores":[k for k,v in values.items() if v is not None],"unavailable_scores":[k for k,v in values.items() if v is None]})
        except Exception as exc:
            logger.warning("Evaluation failed: %s",type(exc).__name__)
            run.root.update(level="ERROR",status_message=type(exc).__name__)
    return values

def schedule(request,result):
    global _executor,_slots
    s=settings();r=current()
    if not s.evaluation_enabled or not r or not r.trace_id or random.random()>=s.evaluation_sample_rate:return
    with _lock:
        if _executor is None:
            _executor=ThreadPoolExecutor(max_workers=s.evaluation_workers,thread_name_prefix="rag-eval")
            _slots=BoundedSemaphore(s.evaluation_workers+s.evaluation_queue_size)
        slots=_slots; executor=_executor
        if not slots.acquire(blocking=False):
            score(r.trace_id,"evaluation_queue_dropped",1)
            return
        try:
            # New worker context intentionally does not inherit the active production trace.
            started=perf_counter()
            def work(req,res,details,trace_id):
                score(trace_id,"evaluation_queue_delay_ms",(perf_counter()-started)*1000)
                return evaluate(req,res,details,trace_id)
            future=executor.submit(work,request.model_copy(deep=True),result.model_copy(deep=True),deepcopy(r.details),r.trace_id)
            future.add_done_callback(lambda _:slots.release())
        except Exception:
            slots.release()

def shutdown():
    global _executor,_slots
    with _lock:
        executor=_executor;_executor=None;_slots=None
    if executor:executor.shutdown(wait=True,cancel_futures=True)
