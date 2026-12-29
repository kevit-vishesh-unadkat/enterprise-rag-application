import json
from app.ingestion.chunker import token_count

def evidence(hit):
    fields = ("chunk_id","file_name","page_number","section","department","version","sheet_name","row_number","row_end","content")
    return {k:getattr(hit,k) for k in fields if getattr(hit,k) is not None}

def build(hits, count, budget):
    selected, seen = [], set()
    remaining = budget
    for hit in hits:
        key = " ".join(hit.content.lower().split())
        if key in seen:
            continue
        size = token_count(json.dumps(evidence(hit),ensure_ascii=False)) + 8
        if size > remaining:
            continue
        selected.append(hit)
        seen.add(key)
        remaining -= size
        if len(selected)>=count:
            break
    return selected
