from uuid import uuid5,NAMESPACE_URL
from app.core.config import settings
from app.schemas.query import Query
from app.services.rag_service import chat
from app.observability.client import get_client,flush
from app.observability.tracing import operation,config_metadata,score
from app.observability.results import record
from app.observability.privacy import content
from .datasets import load,publish
from .online import evaluate

def execute(suite,config,run_name,limit=None,use_judge=True,include_probes=False):
    client=get_client()
    if client is None:raise RuntimeError("Enable observability and configure Langfuse keys first.")
    items=load(suite,include_probes)
    if limit is not None:items=items[:limit]
    dataset,native=publish(client,suite,items)
    lookup={str(uuid5(NAMESPACE_URL,f"{dataset}/{i.id}")):i for i in items}
    if len(native)!=len(items):raise RuntimeError("Langfuse dataset item count differs from local reference count.")
    metadata={**config_metadata(config),"suite":suite,"sample_count":len(items),"judge":use_judge}
    failures=0
    evaluated=0; false_abstentions=0; answerable_count=0; quality_failures=0; quality_scored=0
    try:
        for entry in native:
            item=lookup[entry.id]
            # Expected filters are labels, not passed as explicit filters: test extraction.
            request=Query(question=item.question,history=item.history,config=config)
            try:
                with entry.run(run_name=run_name,run_metadata=metadata) as dataset_span:
                    with operation("enterprise-rag-query","experiment",{**metadata,"golden_id":item.id,"category":item.category}) as run:
                        result=chat(request,config)
                        record(request,result,config)
                        dataset_span.update(output=content(result.answer))
                        details=dict(run.details)
                        score(run.trace_id,"request_success",1)
                    values=evaluate(request,result,details,run.trace_id,item,use_judge)
                evaluated+=1
                if item.answerable is True:
                    answerable_count+=1;false_abstentions+=int(result.insufficient_evidence)
                correctness=values.get("answer_correctness")
                if correctness is not None:
                    quality_scored+=1;quality_failures+=int(correctness<0.8)

            except Exception:
                failures+=1
                print(f"{item.id}: failed; inspect experiment traces")
    finally:
        with operation("enterprise-rag-evaluation-summary","evaluation",{"run_name":run_name,"suite":suite,"attempted":len(items),"completed":evaluated,"answerable_count":answerable_count,"quality_scored":quality_scored}) as summary:
            score(summary.trace_id,"execution_failure_count",failures)
            if answerable_count:score(summary.trace_id,"false_insufficient_data_rate",false_abstentions/answerable_count)
            if quality_scored:score(summary.trace_id,"quality_failure_rate",quality_failures/quality_scored,comment="answer_correctness < 0.8 among scored questions; provisional threshold")
        flush()
    print(f"Langfuse dataset: {dataset}; run: {run_name}; attempted={len(items)}; failures={failures}")
    return failures
