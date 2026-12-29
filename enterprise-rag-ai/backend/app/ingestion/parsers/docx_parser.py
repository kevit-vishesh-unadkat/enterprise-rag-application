from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from app.schemas.chunk import Block
from app.ingestion.table_chunker import records

def parse(path):
    doc = Document(path)
    blocks, lines = [], []
    section = None
    def flush():
        if lines:
            blocks.append(Block(content="\n".join(lines), section=section, extraction_method="docx_text"))
            lines.clear()
    for item in doc.element.body:
        if item.tag.endswith("}p"):
            p = Paragraph(item, doc)
            if p.style and p.style.name.startswith("Heading"):
                flush()
                section = p.text.strip()
            if p.text.strip():
                lines.append(p.text)
        elif item.tag.endswith("}tbl"):
            flush()
            table = Table(item, doc)
            rows = [[c.text for c in r.cells] for r in table.rows]
            if rows:
                blocks.extend(records(rows[0], rows[1:], section=section, extraction_method="docx_table"))
    flush()
    return blocks
