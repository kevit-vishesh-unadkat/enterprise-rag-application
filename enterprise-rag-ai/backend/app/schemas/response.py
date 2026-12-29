from pydantic import BaseModel, Field
from app.schemas.chunk import Hit
from app.schemas.query import Filters

class SearchResult(BaseModel):
    rewritten_query: str
    keywords: list[str] = Field(default_factory=list)
    filters: Filters
    retrieved: list[Hit]
    context: list[Hit]
    latency_ms: dict[str, float]
    token_usage: dict[str, int] = Field(default_factory=dict)
    estimated_cost_usd: float | None = None
    warnings: list[str] = Field(default_factory=list)

class ChatResult(SearchResult):
    answer: str
    citations: list[Hit]
    insufficient_evidence: bool
