import csv
from app.ingestion.table_chunker import records

def parse(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        return records(next(reader, []), reader, extraction_method="csv")
