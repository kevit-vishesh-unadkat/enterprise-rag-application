"""Backfill ready CSV/XLSX/JSON from original uploads, without vector changes."""
import argparse
from app.services.document_service import list_docs,path,lock
from app.database import structured_store
from app.ingestion.pipeline import PARSERS
from app.guardrails.service import screen_document
from app.core.config import settings

def main():
    p=argparse.ArgumentParser();p.add_argument("--apply",action="store_true");a=p.parse_args()
    with lock:
        for doc in list_docs():
            if doc.status!="ready" or doc.file_type not in ("csv","xlsx","json"):continue
            print(doc.file_name,doc.document_id)
            if a.apply:
                if not settings().structured_enabled:raise RuntimeError("Structured store disabled")
                source=path(doc)
                from hashlib import sha256
                if sha256(source.read_bytes()).hexdigest()!=doc.sha256:raise ValueError("Upload hash mismatch")
                screen_document(PARSERS[doc.file_type].parse(source),doc)
                structured_store.index(source,doc)
    if not a.apply:print("Dry run; no changes.")

if __name__=="__main__":main()
