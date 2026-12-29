import re
from .retrieval_metrics import get,context_recall,ranking

def filter_compliance(rows,filters):
    if not rows or not filters:return None
    return sum(all(get(row,k)==v for k,v in filters.items()) for row in rows)/len(rows)

def filter_accuracy(actual,expected):
    if not expected:return None
    # Strict equality including unwanted conditions.
    return float(actual==expected)

def numerical(answer,number,unit):
    if number is None:return None
    values=re.findall(r"(?<![\w.-])-?\d+(?:,\d{3})*(?:\.\d+)?",answer)
    if len(values)!=1:return None  # fall back to rubric for multi-number answers
    return float(abs(float(values[0].replace(",",""))-number)<1e-8 and (not unit or unit.casefold() in answer.casefold()))

def deterministic(request,result,details,golden=None):
    from .citation_metrics import validity,metadata_accuracy
    rows=result.retrieved;context=result.context
    ids=details.get("raw_citation_ids")
    if ids is None and result.citations:ids=[c.chunk_id for c in result.citations]
    out={"citation_validity":validity(ids,context),"metadata_filter_compliance":filter_compliance(rows,result.filters.model_dump(exclude_none=True))}
    if golden is None:return out
    k=details.get("config",{}).get("top_k",len(rows) or 1)
    n=details.get("config",{}).get("final_top_n",len(context) or 1)
    before=ranking(rows,golden.sources,k); after=ranking(details.get("ranked",rows),golden.sources,k)
    out.update(before)
    out.update({f"context_{key}":v for key,v in ranking(context,golden.sources,n).items() if key!="context_precision"})
    out["context_precision"]=ranking(context,golden.sources,n)["context_precision"]
    out["context_recall"]=context_recall(context,golden.sources)
    if details.get("rerank_applied") and before["mrr"] is not None:
        for metric in ("mrr","ndcg_at_k","precision_at_k"):
            out["reranking_delta_"+metric]=after[metric]-before[metric]
    out["metadata_filter_accuracy"]=filter_accuracy(result.filters.model_dump(exclude_none=True),golden.filters)
    out["source_metadata_accuracy"]=metadata_accuracy(result.citations,golden.sources)
    if golden.answerable is not None:out["no_answer_accuracy"]=float(result.insufficient_evidence== (not golden.answerable))
    if golden.answerable is True:out["false_insufficient_data"]=float(result.insufficient_evidence)
    if golden.category.startswith("multi_hop"):out["multi_hop_evidence_coverage"]=out["context_recall"]
    if golden.category != "visual_only":
        out["numerical_accuracy"]=numerical(result.answer,golden.exact_numeric,golden.expected_unit)
    # No adaptive router in baseline. No routing score for static mode.
    return out
