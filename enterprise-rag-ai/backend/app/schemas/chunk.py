from pydantic import BaseModel

class Block(BaseModel):
    content: str
    section: str | None = None
    page_number: int | None = None
    sheet_name: str | None = None
    row_number: int | None = None
    row_end: int | None = None
    extraction_method: str = "text"
    table: bool = False

class Chunk(Block):
    document_id: str
    chunk_id: str
    file_name: str
    file_type: str
    department: str | None = None
    category: str | None = None
    version: str | None = None

class Hit(Chunk):
    retrieval_rank: int | None = None
    retrieval_score: float | None = None
    dense_rank: int | None = None
    dense_score: float | None = None
    sparse_rank: int | None = None
    sparse_score: float | None = None
    rerank_rank: int | None = None
    rerank_score: float | None = None
