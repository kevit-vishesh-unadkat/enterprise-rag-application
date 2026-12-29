import pymupdf as fitz
from PIL import Image
from app.schemas.chunk import Block
from app.ingestion.table_chunker import records
from .image_parser import ocr
from app.observability.tracing import span

def parse(path):
    blocks = []
    with fitz.open(path) as doc:
        if doc.is_encrypted:
            raise ValueError("Encrypted PDF is not supported")
        if len(doc) > 1000:
            raise ValueError("PDF exceeds 1000-page limit")
        section = None
        with span("pdf-page-count",metadata={"page_count":len(doc)}):
            pass
        for page in doc:
            number = page.number + 1
            plain = page.get_text().strip()
            # Render image-only pages (including pages with tiny incidental text layers).
            if len(plain) < 12 and page.get_images():
                pix = page.get_pixmap(matrix=fitz.Matrix(2,2), alpha=False)
                text = ocr(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
                blocks.append(Block(content=text, section=section, page_number=number, extraction_method="ocr"))
                continue
            with span("table-extraction",metadata={"page_number":number}) as observation:
                tables = page.find_tables().tables
                observation.update(metadata={"table_count":len(tables)})
            events = [(t.bbox[1], "table", t) for t in tables]
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    if any(fitz.Rect(line["bbox"]).intersects(fitz.Rect(t.bbox)) for t in tables):
                        continue
                    spans = line["spans"]
                    text = "".join(s["text"] for s in spans).strip()
                    if not text:
                        continue
                    heading = max(s["size"] for s in spans) >= 15 and len(text) < 150
                    events.append((line["bbox"][1], "heading" if heading else "text", text))
            lines = []
            def flush():
                if lines:
                    blocks.append(Block(content="\n".join(lines), section=section, page_number=number, extraction_method="pdf_text"))
                    lines.clear()
            for _, kind, value in sorted(events,key=lambda e:e[0]):
                if kind=="table":
                    flush()
                    rows=value.extract()
                    if len(rows)>1:
                        blocks.extend(records(rows[0], rows[1:], page_number=number, section=section, extraction_method="pdf_table"))
                elif kind=="heading":
                    flush()
                    section=value
                    lines.append(value)
                else:
                    lines.append(value)
            flush()
            if not events:
                pix=page.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
                blocks.append(Block(content=ocr(Image.frombytes("RGB",(pix.width,pix.height),pix.samples)),
                                    section=section,page_number=number,extraction_method="ocr"))
    return blocks
