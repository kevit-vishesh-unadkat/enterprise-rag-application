from pathlib import Path
from uuid import uuid4
import pytest
from app.schemas.chunk import Hit
from app.schemas.document import Document, Metadata
from app.schemas.query import Filters
from app.core.config import RetrievalConfig
from app.ingestion.file_validator import validate
from app.ingestion.pipeline import prepare
from app.ingestion.chunker import split_text, token_count
from app.retrieval.hybrid_search import fuse
from app.retrieval.metadata_filter import explicit_filters, merge
from app.generation.context_builder import build
from app.generation.citation_validator import validate as citations

SAMPLES=Path(__file__).resolve().parents[2]/"data/samples"
def doc(file):
    return Document(document_id=str(uuid4()),file_name=file.name,file_type=file.suffix[1:],sha256="hash",metadata=Metadata(),status="processing",size_bytes=file.stat().st_size)

@pytest.mark.parametrize("name",["employee_policy.txt","hr_policy.md","directory.csv","training.xlsx","finance.docx","inventory.json","it_policy.pdf","facilities.png","facilities.jpg","facilities.jpeg","scanned_visitors.pdf"])
def test_parsers(name,monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings(),"guardrails_enabled",False)
    p=SAMPLES/name
    d=doc(p)
    out=prepare(p,d)
    assert out and len({c.chunk_id for c in out})==len(out)
    if p.suffix!=".pdf":
        assert all(c.page_number is None for c in out)
    if name=="it_policy.pdf":
        assert any(c.page_number==2 and "4001" in c.content and c.table for c in out)
    if name=="directory.csv":
        assert any("Employee: Rahul" in c.content and "Annual Leave: 20 days" in c.content and c.row_number==2 for c in out)
    if name=="scanned_visitors.pdf":
        assert any(c.page_number==1 and c.extraction_method=="ocr" and "8 hours" in c.content for c in out)
    if name.startswith("facilities"):
        assert any(c.extraction_method=="ocr" and "7788" in c.content for c in out)

def hit(id,**kw):
    return Hit(chunk_id=id,document_id="d",file_name="f",file_type="txt",content="evidence "+id,**kw)

def test_fusion():
    a=hit("a",dense_rank=1,dense_score=.8)
    b=hit("b",dense_rank=2,dense_score=.7)
    c=hit("b",sparse_rank=1,sparse_score=10)
    out=fuse([a,b],[c],10)
    assert [h.chunk_id for h in out]==["b","a"]
    assert out[0].dense_score==.7 and out[0].sparse_score==10 and out[0].retrieval_rank==1

def test_filter():
    f=explicit_filters('department=HR version=2026 section="Annual leave"')
    assert f.department=="HR" and f.version=="2026" and f.section=="Annual leave"
    assert merge(f,Filters(department="IT")).department=="IT"
    with pytest.raises(ValueError): Filters(unknown="x")

def test_citation_and_context():
    a,b=hit("a"),hit("b")
    assert len(build([a,a,b],5,500))==2
    assert citations(["a","a"],[a])==[a]
    with pytest.raises(ValueError): citations(["b"],[a])

def test_validation_and_chunking():
    with pytest.raises(ValueError): validate("file.exe",b"x")
    with pytest.raises(ValueError): validate("fake.pdf",b"fake")
    assert validate("x.txt",b"same")==validate("y.txt",b"same")
    out=split_text("word "*140,32,4)
    assert len(out)>1 and all(token_count(c)<=32 for c in out)
    with pytest.raises(ValueError): RetrievalConfig(top_k=3,final_top_n=4)

def test_generator_rejects_invalid_citations(monkeypatch):
    import json
    from types import SimpleNamespace
    from app.generation import generator
    class Completions:
        def create(self, **kwargs):
            return SimpleNamespace(usage=SimpleNamespace(prompt_tokens=10,completion_tokens=3),
              choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({"answer":"unsupported","citation_ids":["not-allowed"],"insufficient_evidence":False})))])
    fake=SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    monkeypatch.setattr(generator,"client",lambda:fake)
    answer, refs, insufficient, usage, warnings=generator.generate("q","q",[],[hit("a")])
    assert insufficient and not refs and warnings and usage["input"]==10

def test_query_rewrite_contract(monkeypatch):
    import json
    from types import SimpleNamespace
    from app.retrieval import query_rewriter
    from app.schemas.query import Message
    class Completions:
        def create(self, **kwargs):
            assert "history" in kwargs["messages"][1]["content"]
            return SimpleNamespace(usage=SimpleNamespace(prompt_tokens=20,completion_tokens=5),
              choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({"query":"HR annual leave","keywords":["leave"],"filters":{"department":"HR"}})))])
    fake=SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    monkeypatch.setattr(query_rewriter,"client",lambda:fake)
    q,k,f,u=query_rewriter.rewrite("What about HR?",[Message(role="user",content="Annual leave")],True)
    assert q=="HR annual leave" and k==["leave"] and f.department=="HR" and u["input"]==20

def test_context_budget():
    assert build([hit("a")],5,1)==[]
