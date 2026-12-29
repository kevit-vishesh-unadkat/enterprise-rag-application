import json
from threading import RLock
from fastapi import APIRouter, HTTPException
from pydantic import ValidationError
from app.core.config import settings, RetrievalConfig
from app.services.document_service import list_docs
from app.schemas.query import Filters

router=APIRouter()
lock=RLock()

def config():
    p=settings().data_dir/"config.json"
    return RetrievalConfig.model_validate_json(p.read_text()) if p.exists() else RetrievalConfig()

@router.get("/config")
def read_config():
    return config()

@router.patch("/config")
def patch_config(patch: dict):
    with lock:
        try:
            updated=RetrievalConfig.model_validate(config().model_dump()|patch)
        except ValidationError as exc:
            raise HTTPException(422, str(exc)) from exc
        p=settings().data_dir/"config.json"
        p.parent.mkdir(parents=True,exist_ok=True)
        tmp=p.with_suffix(".tmp")
        tmp.write_text(updated.model_dump_json())
        tmp.replace(p)
        return updated

@router.get("/metadata/filters")
def metadata_values():
    from app.database.repository import chunks
    values={key:set() for key in Filters.model_fields}
    for doc in list_docs():
        if doc.status!="ready":
            continue
        for chunk in chunks(doc.document_id):
            for k in values:
                if chunk.get(k) is not None:
                    values[k].add(chunk[k])
    return {k:sorted(v) for k,v in values.items()}
