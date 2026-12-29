from openpyxl import load_workbook
from app.ingestion.table_chunker import records

def parse(path):
    wb = load_workbook(path, read_only=True, data_only=True)
    blocks = []
    try:
        for sheet in wb:
            rows = sheet.iter_rows(values_only=True)
            blocks.extend(records(next(rows, []), rows, sheet_name=sheet.title, extraction_method="xlsx"))
    finally:
        wb.close()
    return blocks
