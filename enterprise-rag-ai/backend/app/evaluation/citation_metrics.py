from .retrieval_metrics import matches,get

def validity(ids,context):
    if not isinstance(ids,list):return None if ids is None else 0.0
    if not ids:return None
    allowed={get(c,"chunk_id") for c in context}
    return sum(isinstance(i,str) and i in allowed for i in ids)/len(ids)

def metadata_accuracy(citations,sources):
    # Only evaluate citations for which an independent expected locator exists.
    checked=[]
    for c in citations:
        candidates=[s for s in sources if matches(c,s,location=False) and any(getattr(s,k) is not None for k in ("page_number","row_number","row_end","section","department","version","sheet_name","chunk_id"))]
        if candidates:checked.append(any(matches(c,s) for s in candidates))
    return sum(checked)/len(checked) if checked else None
