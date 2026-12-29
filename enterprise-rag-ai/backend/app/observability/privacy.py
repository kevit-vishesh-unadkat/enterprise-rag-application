import re
from app.core.config import settings

SECRET = re.compile(r"(?i)(?:sk-(?:proj-|lf-)?[a-z0-9_-]{12,}|pk-lf-[a-z0-9_-]{12,}|bearer\s+[a-z0-9._-]+)")
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<!\w)(?:\+\d{1,3}[- ]?)?\d{10,13}(?!\w)")
def sanitize(value):
    if isinstance(value, str):
        for secret in (settings().openai_api_key, settings().qdrant_api_key, settings().langfuse_secret_key, settings().langfuse_public_key):
            if secret:
                value=value.replace(secret,"[REDACTED]")
        return PHONE.sub("[PHONE]",EMAIL.sub("[EMAIL]",SECRET.sub("[SECRET]",value)))[:24000]
    if isinstance(value, dict):
        return {str(k):("[REDACTED]" if any(x in str(k).lower() for x in ("password","api_key","secret_key","authorization")) else sanitize(v)) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [sanitize(x) for x in value]
    if value is None or isinstance(value,(int,float,bool)):
        return value
    return sanitize(str(value))

def content(value):
    return sanitize(value) if settings().trace_content_enabled else {"redacted":True}

def hits(rows):
    output=[]
    for row in rows:
        value=row.model_dump() if hasattr(row,"model_dump") else dict(row)
        if "content" in value:
            value["content"]=content(value["content"])
        # File names can contain PII; keep source names for approved content mode only.
        if not settings().trace_content_enabled:
            for key in ("file_name","section","sheet_name","department","category","version"):
                if key in value:value[key]=None
        output.append(sanitize(value))
    return output
