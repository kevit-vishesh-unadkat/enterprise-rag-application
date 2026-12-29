from app.ingestion.parsers import pdf_parser, docx_parser, csv_parser, excel_parser, text_parser, json_parser, image_parser
from app.ingestion.metadata_extractor import extract_metadata
from app.ingestion.chunker import chunk_blocks,token_count
from app.observability.tracing import span
from app.core.config import settings

from app.guardrails import service as safety

PARSERS = {"pdf":pdf_parser, "docx":docx_parser, "csv":csv_parser, "xlsx":excel_parser,
           "txt":text_parser, "md":text_parser, "json":json_parser, "png":image_parser,
           "jpg":image_parser, "jpeg":image_parser}

def prepare(path, document):
    with span("parsing",metadata={"file_type":document.file_type}) as obs:
        blocks = PARSERS[document.file_type].parse(path)
        obs.update(metadata={"blocks":len(blocks),"table_record_count":sum(b.table for b in blocks),"pages_with_blocks":len({b.page_number for b in blocks if b.page_number is not None}) or None})
    with span("metadata-extraction"):
        document.metadata = extract_metadata(blocks, document.metadata)
    safety.screen_document(blocks,document)
    from app.ingestion.vision import blocks as visual_blocks
    blocks.extend(visual_blocks(path,document,blocks))
    # All derived text remains subject to the same ingestion policy.
    s = settings()
    with span("chunking") as obs:
        chunks = chunk_blocks(blocks, document, s.chunk_size, s.chunk_overlap)
        obs.update(metadata={"chunk_count":len(chunks),"avg_chunk_tokens":sum(token_count(c.content) for c in chunks)/len(chunks) if chunks else None})
    if not chunks:
        raise ValueError("No extractable text; check document and OCR language")
    return chunks
