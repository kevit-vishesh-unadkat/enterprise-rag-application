from app.schemas.chunk import Block
from app.observability.tracing import span

def records(headers, rows, *, start=2, **meta):
    with span("table-row-extraction",metadata={"extraction_method":meta.get("extraction_method")}) as obs:
        result=_records(headers,rows,start=start,**meta)
        obs.update(metadata={"table_record_count":len(result)})
        return result

def _records(headers, rows, *, start=2, **meta):
    labels = [str(x).strip() if x is not None and str(x).strip() else f"Column {i+1}" for i,x in enumerate(headers)]
    out = []
    for n, row in enumerate(rows, start):
        if not any(v is not None and str(v).strip() for v in row):
            continue
        fields = [f"{labels[i] if i < len(labels) else f'Column {i+1}'}: {'' if v is None else v}" for i,v in enumerate(row)]
        out.append(Block(content="; ".join(fields), row_number=n, row_end=n, table=True, **meta))
    return out
