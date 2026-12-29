def validate(ids, context):
    if not isinstance(ids,list) or not all(isinstance(i,str) for i in ids):
        raise ValueError("Invalid citation list")
    allowed = {c.chunk_id:c for c in context}
    if any(i not in allowed for i in ids):
        raise ValueError("Model cited a chunk outside supplied context")
    return [allowed[i] for i in dict.fromkeys(ids)]
