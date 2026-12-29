import re
from app.schemas.document import Metadata

def extract_metadata(blocks, supplied: Metadata) -> Metadata:
    text = "\n".join(b.content for b in blocks[:3])[:3000]
    found = {}
    for field in ("department", "category", "version"):
        m = re.search(rf"(?im)^\s*{field}\s*:\s*([^\n;]+)", text)
        if m:
            found[field] = m.group(1).strip()[:100]
    found.update(supplied.model_dump(exclude_none=True))
    return Metadata(**found)
