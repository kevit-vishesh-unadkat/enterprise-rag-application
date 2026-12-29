import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from uuid import uuid4
from app.core.config import settings
from app.schemas.document import Document, Metadata
from app.ingestion.file_validator import validate
from app.ingestion.pipeline import prepare
from app.database import repository, structured_store
from app.core.cache import invalidate
from app.observability.tracing import span,current
from app.observability.privacy import content

lock=RLock()

@contextmanager
def connection():
    root=settings().data_dir
    root.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(root/"catalog.sqlite3",timeout=30)
    try:
        with conn:
            conn.execute("CREATE TABLE IF NOT EXISTS docs (id TEXT PRIMARY KEY, sha TEXT UNIQUE, data TEXT NOT NULL)")
            yield conn
    finally:
        conn.close()

def list_docs():
    with connection() as c:
        return [Document.model_validate_json(row[0]) for row in c.execute("SELECT data FROM docs ORDER BY rowid DESC")]

def get(id):
    with connection() as c:
        row=c.execute("SELECT data FROM docs WHERE id=?", (id,)).fetchone()
    if not row:
        raise KeyError(id)
    return Document.model_validate_json(row[0])

def save(doc):
    with connection() as c:
        c.execute("INSERT INTO docs VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data", (doc.document_id,doc.sha256,doc.model_dump_json()))

def path(doc):
    folder=settings().data_dir/"uploads"
    folder.mkdir(parents=True,exist_ok=True)
    return folder/f"{doc.document_id}.{doc.file_type}"

def process(doc):
    with span("per-document-processing",metadata={"document_id":doc.document_id,"file_type":doc.file_type,"size_bytes":doc.size_bytes}) as obs:
        result=_process(doc)
        obs.update(metadata={"status":result.status,"chunks":result.chunk_count},level="ERROR" if result.status=="failed" else "DEFAULT")
        return result

def _process(doc):
    doc.status="processing"
    doc.error=None
    doc.chunk_count=0
    save(doc)
    try:
        chunks=prepare(path(doc),doc)
        structured_store.index(path(doc),doc)
        repository.delete(doc.document_id)
        repository.index(chunks)
        doc.status="ready"
        doc.chunk_count=len(chunks)
    except Exception as exc:
        doc.status="failed"
        if current():current().details.setdefault("ingestion_errors",[]).append(type(exc).__name__)
        message=str(exc).replace(settings().openai_api_key, "[redacted]") if settings().openai_api_key else str(exc)
        if settings().qdrant_api_key:
            message=message.replace(settings().qdrant_api_key,"[redacted]")
        doc.error=f"{type(exc).__name__}: {message[:350]}"
        try:
            repository.delete(doc.document_id)
            structured_store.delete(doc.document_id)
        except Exception:
            pass
    save(doc)
    invalidate()
    return doc

def upload(name, data, metadata):
    with span("upload-validation",metadata={"size_bytes":len(data)}):
        file_type,digest=validate(name,data)
    with lock:
        with span("duplicate-detection"):
            with connection() as c:
                row=c.execute("SELECT data FROM docs WHERE sha=?", (digest,)).fetchone()
        if row:
            doc=Document.model_validate_json(row[0])
            return {"file_name":name,"status":"duplicate","document":doc,"error":"Identical bytes already uploaded; use reindex to retry"}
        doc=Document(document_id=str(uuid4()),file_name=Path(name).name,file_type=file_type,
            sha256=digest,metadata=metadata,status="processing",size_bytes=len(data))
        path(doc).write_bytes(data)
        save(doc)
        doc=process(doc)
        return {"file_name":name,"status":doc.status,"document":doc,"error":doc.error}

def reindex(id):
    with lock:
        return process(get(id))

def delete(id):
    with lock:
        doc=get(id)
        doc.status="processing"
        save(doc)
        repository.delete(id)
        structured_store.delete(id)
        invalidate()
        path(doc).unlink(missing_ok=True)
        with connection() as c:
            c.execute("DELETE FROM docs WHERE id=?", (id,))

def recover():
    for doc in list_docs():
        if doc.status=="processing":
            doc.status="failed"
            doc.error="Interrupted during indexing; retry to rebuild"
            save(doc)
