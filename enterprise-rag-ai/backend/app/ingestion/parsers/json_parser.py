import json
from app.schemas.chunk import Block

def parse(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = data if isinstance(data, list) else [data]
    return [Block(content=json.dumps(row, ensure_ascii=False), row_number=i, row_end=i, table=True, extraction_method="json") for i,row in enumerate(rows,1)]
