from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass,field
from time import perf_counter
from uuid import uuid4
from app.core.config import settings
from app.core.logging import logger
from .client import get_client
from .privacy import sanitize,content
from .metrics import usage_details,estimated_cost,summarize

@dataclass
class Run:
    trace_id: str | None = None
    root: object | None = None
    calls: list = field(default_factory=list)
    stages: dict = field(default_factory=dict)
    fallback_count: int = 0
    retry_count: int = 0
    timeout_count: int = 0
    details: dict = field(default_factory=dict)
    start: float = field(default_factory=perf_counter)
    kind: str = "query"

_active=ContextVar("rag_trace",default=None)
_attempts=ContextVar("provider_attempts",default=None)

def current(): return _active.get()

def safe(fn,*args,**kwargs):
    try: return fn(*args,**kwargs)
    except Exception as exc:
        logger.warning("Telemetry operation failed: %s",type(exc).__name__)
        return None

class Observation:
    def __init__(self,raw=None):
        self.raw=raw
        self.metadata={}; self.trace_metadata={}
    @property
    def trace_id(self): return getattr(self.raw,"trace_id",None)
    def update(self,**kwargs):
        if self.raw is not None:
            if "metadata" in kwargs:
                self.metadata.update(kwargs["metadata"]); kwargs["metadata"]=self.metadata
            safe(lambda:self.raw.update(**sanitize(kwargs)))
    def trace(self,**kwargs):
        if self.raw is not None:
            if "metadata" in kwargs:
                self.trace_metadata.update(kwargs["metadata"]); kwargs["metadata"]=self.trace_metadata
            safe(lambda:self.raw.update_trace(**sanitize(kwargs)))

@contextmanager
def span(name,*,as_type="span",metadata=None,input=None,model=None,trace_context=None):
    cm=None; raw=None; t=perf_counter()
    c=safe(get_client)
    if c:
        kw=dict(name=name,as_type=as_type,metadata=sanitize(metadata or {}))
        if input is not None:kw["input"]=content(input)
        if model:kw["model"]=model
        if trace_context:kw["trace_context"]=trace_context
        try:
            cm=c.start_as_current_observation(**kw)
            raw=cm.__enter__()
        except Exception as exc:
            logger.warning("Telemetry span failed: %s",type(exc).__name__)
            cm=None
    obs=Observation(raw)
    obs.metadata.update(metadata or {})
    try:
        yield obs
    except BaseException as exc:
        obs.update(level="ERROR",status_message=type(exc).__name__)
        if current() and ("Timeout" in type(exc).__name__ or type(exc).__name__=="TimeoutExpired"):
            # Count terminal timeout once at the provider/OCR layer, not at every parent.
            if name in ("query-rewriting","answer-generation","dense-query-embedding","dense-document-embedding","ocr","judge-generation"):
                current().timeout_count+=1
        raise
    finally:
        ms=round((perf_counter()-t)*1000,3)
        if current():
            current().stages.setdefault(name,[]).append(ms)
        obs.update(metadata={"duration_ms":ms})
        if cm is not None:
            safe(cm.__exit__,None,None,None)

@contextmanager
def operation(name,kind,metadata=None,trace_context=None):
    run=Run(kind=kind); token=_active.set(run)
    try:
        with span(name,metadata=metadata,trace_context=trace_context) as root:
            run.root=root;run.trace_id=root.trace_id
            root.trace(name=name,tags=[kind,settings().app_version],metadata=metadata or {})
            try: yield run
            finally:
                total=round((perf_counter()-run.start)*1000,3)
                root.update(metadata={"wall_ms":total,"stage_ms":run.stages,"fallback_count":run.fallback_count,
                    "retry_count":run.retry_count,"timeout_count":run.timeout_count,"remote_provider_calls":len(run.calls),"remote_calls_by_purpose":{k:sum(c.get("purpose")==k for c in run.calls) for k in {c.get("purpose") for c in run.calls}},"rewrite_executed":run.details.get("rewrite_executed"),"structured_route":run.details.get("structured_route"),"rewrite_recovery_success":run.details.get("rewrite_recovery_success"),"guardrail_wall_ms":run.details.get("guardrail_wall_ms"),"guardrail_local_validation_ms":run.details.get("guardrail_local_validation_ms"),"guardrail_remote_validation_ms":run.details.get("guardrail_remote_validation_ms"),"guardrail_checks":run.details.get("guardrail_checks"),"guardrail_duplicate_checks_saved":run.details.get("guardrail_duplicate_checks_saved",0),**summarize(run.calls)})
    finally:_active.reset(token)

def capture(**kwargs):
    r=current()
    if r:r.details.update(kwargs)

def fallback(component,exc):
    r=current()
    if r:
        r.fallback_count+=1
        r.details.setdefault("fallbacks",[]).append({"component":component,"error_type":type(exc).__name__})

def request_hook(request):
    attempts=_attempts.get()
    if attempts is not None: attempts.append(1)

def provider_call(name,kind,model,invoke,*,input=None,capture_output=True):
    attempts=[];token=_attempts.set(attempts)
    with span(name,as_type="embedding" if kind=="embedding" else "generation",model=model,input=input) as obs:
        info={"purpose":name,"kind":kind,"model":model,"usage":None,"cost":None}
        try:
            result=invoke()
            u=usage_details(getattr(result,"usage",None))
            info["usage"]=u; info["cost"]=estimated_cost(u,kind)
            kw={}
            if u:kw["usage_details"]=u
            if info["cost"] is not None:kw["cost_details"]=info["cost"]
            # Let Langfuse use model pricing if local prices are missing.
            if kind!="embedding" and capture_output:
                try:kw["output"]=content(result.choices[0].message.content)
                except Exception:pass
            obs.update(**kw,metadata={"pricing":"configured_estimate" if info["cost"] is not None else "native_or_unknown"})
            return result
        finally:
            retries=max(0,len(attempts)-1)
            obs.update(metadata={"retry_count":retries,"attempt_count":len(attempts) or None})
            r=current()
            if r:
                r.calls.append(info);r.retry_count+=retries
            _attempts.reset(token)

def score(trace_id,name,value,comment="",observation_id=None):
    if not trace_id or value is None:return
    c=safe(get_client)
    if c:
        kw={"trace_id":trace_id,"name":name,"value":float(value),"data_type":"NUMERIC","comment":sanitize(comment)[:1000]}
        if observation_id:kw["observation_id"]=observation_id
        safe(c.create_score,**kw)

def config_metadata(config):
    s=settings()
    return {**config.model_dump(),"model":s.openai_model,"embedding_model":s.embedding_model,"reranker_model":s.reranker_model,
            "chunk_size":s.chunk_size,"chunk_overlap":s.chunk_overlap,"collection":s.collection,
            "prompt_version":s.prompt_version,"app_version":s.app_version,"environment":s.app_environment}
