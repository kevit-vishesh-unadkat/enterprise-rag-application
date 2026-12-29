import re
from app.schemas.query import Filters

def explicit_filters(question):
    # Deterministic support for field=value, including quoted values.
    fields = "|".join(Filters.model_fields)
    matches = re.findall(rf"\b({fields})\s*=\s*(?:\"([^\"]+)\"|'([^']+)'|([^\s,;?]+))", question, re.I)
    return Filters(**{key.lower(): a or b or c for key,a,b,c in matches})

def merge(auto, manual):
    return Filters(**(auto.model_dump(exclude_none=True) | manual.model_dump(exclude_none=True)))

def qdrant_filter(filters, ready_ids=None):
    from qdrant_client import models as m
    conditions = [m.FieldCondition(key=k, match=m.MatchValue(value=v)) for k,v in filters.model_dump(exclude_none=True).items()]
    if ready_ids is not None:
        conditions.append(m.FieldCondition(key="document_id", match=m.MatchAny(any=ready_ids)))
    return m.Filter(must=conditions) if conditions else None
