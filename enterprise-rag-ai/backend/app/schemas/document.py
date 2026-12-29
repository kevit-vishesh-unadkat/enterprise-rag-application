from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    department: str | None = Field(None, max_length=100)
    category: str | None = Field(None, max_length=100)
    version: str | None = Field(None, max_length=100)
    section: str | None = Field(None, max_length=200)

class Document(BaseModel):
    document_id: str
    file_name: str
    file_type: str
    sha256: str
    metadata: Metadata
    status: Literal["processing", "ready", "failed"]
    chunk_count: int = 0
    error: str | None = None
    size_bytes: int
