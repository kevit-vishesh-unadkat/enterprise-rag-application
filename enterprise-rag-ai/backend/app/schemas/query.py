from pydantic import BaseModel, Field, ConfigDict
from typing import Literal
from app.core.config import RetrievalConfig

class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    department: str | None = None
    category: str | None = None
    version: str | None = None
    file_name: str | None = None
    file_type: str | None = None
    section: str | None = None
    document_id: str | None = None
    sheet_name: str | None = None
    page_number: int | None = Field(None, ge=1)

class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)

class Query(BaseModel):
    question: str = Field(min_length=1, max_length=8000)
    history: list[Message] = Field(default_factory=list, max_length=20)
    filters: Filters = Field(default_factory=Filters)
    config: RetrievalConfig | None = None
