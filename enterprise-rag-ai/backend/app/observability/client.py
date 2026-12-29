from functools import lru_cache
from app.core.config import settings
from app.core.logging import logger

@lru_cache(maxsize=1)
def get_client():
    s=settings()
    if not s.observability_enabled or not s.langfuse_public_key or not s.langfuse_secret_key:
        return None
    try:
        from langfuse import Langfuse
        return Langfuse(public_key=s.langfuse_public_key,secret_key=s.langfuse_secret_key,
            base_url=s.langfuse_base_url,environment=s.app_environment,release=s.app_version,
            timeout=5)
    except Exception as exc:
        logger.warning("Telemetry initialization failed: %s",type(exc).__name__)
        return None

def flush():
    try:
        c=get_client()
        if c: c.flush()
    except Exception as exc:
        logger.warning("Telemetry flush failed: %s",type(exc).__name__)
