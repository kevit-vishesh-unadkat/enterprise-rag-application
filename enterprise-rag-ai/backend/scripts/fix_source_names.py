"""Restore known benchmark names by exact SHA-256 without re-embedding."""
import argparse,hashlib
from pathlib import Path
from app.core.config import settings
from app.services.document_service import list_docs,save,lock
from app.database.qdrant_client import db
from app.database import repository
from app.core.cache import invalidate

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    sources=settings().data_dir/"evaluation"/"complex_sources"
    names={}
    for f in sources.iterdir():
        if f.is_file():names.setdefault(hashlib.sha256(f.read_bytes()).hexdigest(),[]).append(f.name)
    with lock:
        for doc in list_docs():
            matches=names.get(doc.sha256,[])
            if len(matches)!=1 or doc.status!="ready":continue
            name=matches[0];rows=repository.chunks(doc.document_id)
            if not rows or (doc.file_name==name and all(r.get("file_name")==name for r in rows)):continue
            print(f"{doc.file_name} -> {name}")
            if a.apply:
                db().set_payload(collection_name=settings().collection,payload={"file_name":name},points=[r["chunk_id"] for r in rows],wait=True)
                doc.file_name=name;save(doc);invalidate()
    if not a.apply:print("Dry run; no changes.")

if __name__=="__main__":main()
