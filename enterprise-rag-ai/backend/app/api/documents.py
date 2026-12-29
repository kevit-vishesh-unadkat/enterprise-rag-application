from fastapi import APIRouter, File, Form, UploadFile, HTTPException
from starlette.concurrency import run_in_threadpool
from app.schemas.document import Metadata
from app.services import document_service as service
from app.database.repository import chunks
from app.core.config import settings
from app.observability.tracing import span,current,score
from uuid import uuid4

router=APIRouter(prefix="/documents")

@router.post("/upload")
async def upload(files: list[UploadFile]=File(...), metadata: str=Form("{}")):
    try:
        meta=Metadata.model_validate_json(metadata)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if len(files)>settings().max_files:
        raise HTTPException(413,"Too many files in one request")
    results=[]
    batch_id=uuid4().hex
    for file in files:
        name=file.filename or "unnamed"
        with span("ingestion-file",metadata={"batch_id":batch_id,"file_type":name.rsplit(".",1)[-1]}) as obs:
            try:
                data=await file.read(settings().max_upload_mb*1024**2+1)
                item=await run_in_threadpool(service.upload,name,data,meta)
            except Exception as exc:
                item={"file_name":name,"status":"failed","error":str(exc)[:350]}
                obs.update(level="ERROR",status_message=type(exc).__name__)
            finally:
                await file.close()
            results.append(item)
            doc=item.get("document")
            obs.update(metadata={"status":item["status"],"document_id":doc.document_id if doc else None,"failure_type":(current().details.get("ingestion_errors") or [None])[-1] if current() and item["status"]=="failed" else None},level="ERROR" if item["status"]=="failed" else "DEFAULT")
    if current():
        r=current()
        counts={s:sum(i["status"]==s for i in results) for s in ("ready","failed","duplicate")}
        r.root.update(metadata={"batch_id":batch_id,**counts,"attempted_new_files":counts["ready"]+counts["failed"]})
        eligible=counts["ready"]+counts["failed"]
        if eligible:
            score(r.trace_id,"ingestion_success_rate",counts["ready"]/eligible,comment=f"n={eligible}; duplicates excluded")
            score(r.trace_id,"ingestion_failure_rate",counts["failed"]/eligible,comment=f"n={eligible}; duplicates excluded")
        for state,count in counts.items():score(r.trace_id,"ingestion_"+state+"_files",count)
    return results

@router.get("")
def list_documents():
    return service.list_docs()

def checked(id):
    try:
        return service.get(id)
    except KeyError:
        raise HTTPException(404,"Document not found")

@router.get("/{id}")
def document(id: str):
    return checked(id)

@router.get("/{id}/chunks")
def document_chunks(id: str):
    doc=checked(id)
    rows=chunks(id) if doc.status=="ready" else []
    from app.guardrails.service import screen_candidates
    screen_candidates(rows)
    return rows

@router.delete("/{id}")
def delete_document(id: str):
    checked(id)
    service.delete(id)
    return {"deleted":id}

@router.post("/{id}/reindex")
@router.post("/{id}/retry")
def reindex(id: str):
    checked(id)
    doc=service.reindex(id)
    if current():
        score(current().trace_id,"ingestion_success_rate",int(doc.status=="ready"))
        score(current().trace_id,"ingestion_failure_rate",int(doc.status=="failed"))
    return doc
