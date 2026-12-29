from pathlib import Path
from functools import lru_cache
from typing import Literal
from pydantic import BaseModel, Field, model_validator, ConfigDict
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_api_key: str | None = None
    collection: str = "enterprise_rag"
    data_dir: Path = ROOT / "data"
    max_upload_mb: int = 25
    max_files: int = 20
    chunk_size: int = 512
    chunk_overlap: int = 64
    embedding_batch_size: int = 64
    context_token_budget: int = 4500
    ocr_language: str = "eng"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    cors_origin: str = "http://localhost:5173"
    input_price_per_million: float | None = None
    output_price_per_million: float | None = None
    embedding_price_per_million: float | None = None
    observability_enabled: bool = False
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"
    app_environment: str = "development"
    app_version: str = "phase-4"
    trace_content_enabled: bool = False
    evaluation_enabled: bool = False
    evaluation_sample_rate: float = Field(0.1, ge=0, le=1)
    evaluator_model: str = "gpt-4.1-mini"
    evaluation_timeout: float = Field(45, gt=0, le=300)
    evaluation_workers: int = Field(2, ge=1, le=8)
    evaluation_queue_size: int = Field(16, ge=1, le=200)
    evaluator_input_price_per_million: float | None = None
    evaluator_output_price_per_million: float | None = None
    guardrails_enabled: bool = True
    guardrails_pii_enabled: bool = True
    guardrails_input_injection: bool = True
    guardrails_toxicity_enabled: bool = True
    guardrails_document_injection: bool = True
    guardrails_context_injection: bool = True
    guardrails_provenance_enabled: bool = False
    guardrails_model: str = "gpt-4.1-mini"
    guardrails_injection_threshold: float = Field(0.9, ge=0, le=1)
    guardrails_toxicity_threshold: float = Field(0.9, ge=0, le=1)
    conditional_rewrite: bool = True
    guardrails_reuse_checks: bool = True
    skip_unchanged_derived: bool = True
    rewrite_model: str = "gpt-4.1-mini"
    rewrite_recovery: bool = True
    parallel_hybrid: bool = True
    adaptive_top_k: bool = False
    embedding_cache_size: int = Field(256, ge=0, le=4096)
    embedding_cache_ttl: int = Field(300, ge=1, le=3600)
    structured_enabled: bool = True
    structured_llm_plan: bool = False
    structured_max_rows: int = Field(100000, ge=1, le=1000000)
    structured_result_limit: int = Field(30, ge=1, le=100)
    structured_timeout: float = Field(5, gt=0, le=30)
    vision_enabled: bool = False
    vision_external_approved: bool = False
    vision_model: str = "gpt-4.1-mini"
    vision_max_regions: int = Field(8, ge=1, le=50)
    vision_cache_enabled: bool = True
    # Offline experiments override model only in their own process.
    prompt_version: str = "phase1-v1"


@lru_cache
def settings():
    return Settings()

class RetrievalConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["dense", "sparse", "hybrid"] = "hybrid"
    top_k: int = Field(20, ge=1, le=100)
    final_top_n: int = Field(5, ge=1, le=30)
    rewrite: bool = True
    metadata_filtering: bool = True
    rerank: bool = False

    @model_validator(mode="after")
    def check_limits(self):
        if self.final_top_n > self.top_k:
            raise ValueError("final_top_n must not exceed top_k")
        return self
