import re
from uuid import uuid5, UUID
from functools import lru_cache
from app.schemas.chunk import Chunk

@lru_cache
def encoder():
    import tiktoken
    return tiktoken.get_encoding("cl100k_base")

def token_count(text):
    return len(encoder().encode(text, disallowed_special=()))

def clean(text):
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.replace("\x00", "").splitlines()).strip()

def split_text(text, size, overlap):
    if not 0 <= overlap < size:
        raise ValueError("chunk overlap must be smaller than chunk size")
    if token_count(text) <= size:
        return [text]
    # Recursive boundary selection; hard split only when no paragraph/sentence/word break fits.
    enc = encoder()
    tokens = enc.encode(text, disallowed_special=())
    out, pos = [], 0
    while pos < len(tokens):
        end = min(pos + size, len(tokens))
        if end < len(tokens):
            candidate = enc.decode(tokens[pos:end])
            for sep in ("\n\n", "\n", ". ", " "):
                index = candidate.rfind(sep)
                if index > len(candidate) * .55:
                    end = pos + len(enc.encode(candidate[:index+len(sep)], disallowed_special=()))
                    end = min(end, pos + size)
                    break
        out.append(enc.decode(tokens[pos:end]).strip())
        if end == len(tokens):
            break
        pos = max(pos + 1, end - overlap)
    return out

def chunk_blocks(blocks, document, size, overlap):
    result = []
    for block in blocks:
        text = clean(block.content)
        if not text:
            continue
        # A labeled record is atomic. Oversized rows fail rather than lose column associations.
        if block.table and token_count(text) > size:
            raise ValueError(f"Table record {block.row_number} exceeds chunk size; increase CHUNK_SIZE")
        pieces = [text] if block.table else split_text(text, size, overlap)
        for piece in pieces:
            meta = document.metadata.model_dump()
            meta.update(block.model_dump(exclude_none=True, exclude={"content"}))
            result.append(Chunk(**meta, content=piece, document_id=document.document_id,
                chunk_id=str(uuid5(UUID(document.document_id), str(len(result)))),
                file_name=document.file_name, file_type=document.file_type))
    return result
