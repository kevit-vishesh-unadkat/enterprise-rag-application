from functools import lru_cache
from app.core.config import settings

@lru_cache
def db():
    from qdrant_client import QdrantClient
    s = settings()
    return QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key, timeout=60)
