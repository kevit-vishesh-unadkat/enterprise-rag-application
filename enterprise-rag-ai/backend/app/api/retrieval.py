from fastapi import APIRouter
from app.schemas.query import Query
from app.schemas.response import SearchResult
from app.retrieval.pipeline import retrieve
from app.api.settings import config
from app.observability.results import record
from app.observability.tracing import safe

router=APIRouter(prefix="/retrieval")

@router.post("/search",response_model=SearchResult)
def search(request: Query):
    selected=request.config or config()
    result=retrieve(request,selected)
    safe(record,request,result,selected)
    return result
