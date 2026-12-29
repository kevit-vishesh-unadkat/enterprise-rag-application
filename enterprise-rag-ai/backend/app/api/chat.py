from fastapi import APIRouter
from app.schemas.query import Query
from app.schemas.response import ChatResult
from app.services.rag_service import chat
from app.api.settings import config
from app.observability.results import record
from app.observability.tracing import safe

router=APIRouter(prefix="/chat")

@router.post("/query",response_model=ChatResult)
def ask(request: Query):
    selected=request.config or config()
    result=chat(request,selected)
    safe(record,request,result,selected)
    from app.evaluation.online import schedule
    safe(schedule,request,result)
    return result
