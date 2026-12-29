from contextlib import contextmanager
from types import SimpleNamespace
import pytest
from app.evaluation.schemas import Source,Judgment
from app.evaluation.retrieval_metrics import ranking,context_recall
from app.evaluation.citation_metrics import validity,metadata_accuracy
from app.evaluation.pipeline_metrics import filter_compliance,filter_accuracy,numerical
from app.evaluation.generation_metrics import scores
from app.evaluation.datasets import load
from app.observability import tracing
from app.observability.privacy import content,sanitize
from app.core.config import settings

def row(id,content="entitlement 24 days",page=3):
    return dict(chunk_id=id,content=content,file_name="hr.pdf",page_number=page,department="HR")

def test_retrieval_labels_and_short_lists():
    s=[Source(file_name="hr.pdf",contains="24 days",page_number=3)]
    values=ranking([row("bad","unrelated"),row("good"),row("duplicate")],s,5)
    assert values["precision_at_k"]==.2
    assert values["recall_at_k"]==1
    assert values["mrr"]==.5
    assert values["context_precision"]==.5
    assert 0<values["ndcg_at_k"]<1
    assert context_recall([row("wrong",page=9)],s)==0
    assert ranking([],[],5)["mrr"] is None

def test_citations_filters_numbers():
    s=[Source(file_name="hr.pdf",contains="24 days",page_number=3)]
    assert validity(["1","missing"],[row("1")])==.5
    assert validity([],[]) is None
    assert metadata_accuracy([row("1",page=9)],s)==0
    assert filter_compliance([row("1"),{**row("2"),"department":"IT"}],{"department":"HR"})==.5
    assert filter_accuracy({"department":"HR","version":"2026"},{"department":"HR"})==0
    assert numerical("INR 4,500",4500,"INR")==1
    assert numerical("18 of 20",18,None) is None

def test_judge_validation():
    fields={k:None for k in Judgment.model_fields}
    fields.update(factual_claims=4,supported_claims=3,citation_requiring_claims=3,citation_supported_claims=2,citation_count=2,correct_citation_count=1,answer_relevancy=.8,rationale="example")
    j=Judgment.model_validate(fields)
    values=scores(j,None,{})
    assert values["faithfulness"]==.75 and values["hallucination_rate"]==.25
    assert values["citation_completeness"]==pytest.approx(2/3)
    assert "answer_correctness" not in values
    with pytest.raises(ValueError):Judgment.model_validate({**fields,"supported_claims":5})

def test_dataset():
    assert len(load("sample"))==10
    assert len(load("complex",True))==45
    assert len(load("complex"))==41
    assert next(i for i in load("complex") if i.id=="A44").history

class FakeSpan:
    trace_id="trace-123"
    def __init__(self):self.fields={};self.metadata={}
    def update(self,**kwargs):self.fields.update(kwargs)
    def update_trace(self,**kwargs):self.metadata.update(kwargs)

class FakeClient:
    def __init__(self):self.spans={};self.scores=[]
    @contextmanager
    def start_as_current_observation(self,**kwargs):
        obj=FakeSpan();self.spans[kwargs["name"]]=obj
        yield obj
    def create_score(self,**kwargs):self.scores.append(kwargs)

def test_tracing_usage_privacy_and_score(monkeypatch):
    client=FakeClient()
    monkeypatch.setattr(tracing,"get_client",lambda:client)
    monkeypatch.setattr(settings(),"trace_content_enabled",False)
    with tracing.operation("root","query",{"version":"2"}) as r:
        r.root.update(metadata={"one":1})
        result=tracing.provider_call("generation","generation","model",lambda:SimpleNamespace(usage=SimpleNamespace(prompt_tokens=10,completion_tokens=2,total_tokens=12)),input="private")
        tracing.score(r.trace_id,"metric",.9)
    assert client.spans["root"].fields["metadata"]["one"]==1
    assert client.spans["root"].fields["metadata"]["input_tokens"]==10
    assert client.scores[0]["trace_id"]=="trace-123"
    assert content("test@example.com")=={"redacted":True}
    assert "test@example.com" not in sanitize("test@example.com")
    assert result.usage.total_tokens==12

def test_telemetry_failure_never_breaks_operation(monkeypatch):
    def fail():raise RuntimeError("down")
    monkeypatch.setattr(tracing,"get_client",fail)
    with tracing.operation("root","query") as r:
        assert tracing.provider_call("generation","generation","model",lambda:"answer")=="answer"
        tracing.score(r.trace_id,"metric",1)

def test_evaluator_failure_isolated(monkeypatch):
    from app.evaluation import online
    from app.schemas.query import Query,Filters
    from app.schemas.response import ChatResult
    def fail(*a):raise RuntimeError("judge failed")
    monkeypatch.setattr(online,"judge",fail)
    result=ChatResult(rewritten_query="q",filters=Filters(),retrieved=[],context=[],latency_ms={},answer="unknown",citations=[],insufficient_evidence=True)
    values=online.evaluate(Query(question="q"),result,{},None)
    assert values["faithfulness"] is None
    assert result.answer=="unknown"

def test_publish_native_dataset(monkeypatch):
    from app.evaluation.datasets import publish
    class Fake:
        def __init__(self):self.items=[]
        def create_dataset(self,**kwargs):self.name=kwargs["name"]
        def create_dataset_item(self,**kwargs):self.items.append(SimpleNamespace(id=kwargs["id"]))
        def get_dataset(self,name):return SimpleNamespace(items=self.items)
    f=Fake()
    name,items=publish(f,"sample",load("sample")[:2])
    assert name.startswith("enterprise-rag-sample-") and len(items)==2
