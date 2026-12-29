import json
from uuid import uuid4
from pathlib import Path
from app.core.cache import TTLCache
from app.core.config import settings
from app.schemas.document import Document,Metadata
from app.schemas.query import Filters
from app.database import structured_store as store
from app.retrieval.structured_search import Plan,Condition,compile_plan,aggregate_plan,evidence
from app.retrieval.query_router import rewrite_reason
from app.ingestion.vision import Value,Visual
import pytest

def doc(file,kind="csv"):
    from hashlib import sha256
    return Document(document_id=str(uuid4()),file_name=file.name,file_type=kind,sha256=sha256(file.read_bytes()).hexdigest(),metadata=Metadata(department="IT"),status="ready",size_bytes=file.stat().st_size)

def test_full_aggregate_and_scope(tmp_path,monkeypatch):
    monkeypatch.setattr(settings(),"data_dir",tmp_path)
    f=tmp_path/"claims.csv";f.write_text("employee_id,status,amount\nAN-1,Paid,10\nAN-2,Paid,20\nAN-3,Open,100\nAN-4,Paid,\n")
    d=doc(f);store.index(f,d)
    assert not store.catalog([d],Filters(department="HR"))
    e=store.catalog([d],Filters(department="IT"))[0]
    assert e["columns"]["amount"]=="BIGINT"
    p=aggregate_plan("sum amount in claims.csv where status = Paid",[e])
    assert p
    sql,args=compile_plan(p,e)
    assert args==["Paid"]
    assert store.query(sql,args)==[(30,3,2,5)]
    h=evidence(p,e)[0]
    assert h.extraction_method=="duckdb_aggregate" and h.row_number is None
    assert json.loads(h.content)["matching_row_count"]==3
    p=aggregate_plan("sum amount in claims.csv group by status",[e])
    assert p.group_by=="status"
    assert len(store.query(*compile_plan(p,e)))==2
    d.status="processing";assert not store.catalog([d],Filters())
    d.status="ready"
    store.delete(d.document_id);assert not store.catalog([d],Filters())

def test_parameter_safety(tmp_path,monkeypatch):
    monkeypatch.setattr(settings(),"data_dir",tmp_path)
    f=tmp_path/"claims.csv";f.write_text("status,amount\nPaid,1\n")
    d=doc(f);store.index(f,d);e=store.catalog([d],Filters())[0]
    p=Plan(dataset_id=e["id"],operation="count",conditions=[Condition(column="status",value="Paid' OR 1=1; DROP TABLE rag_catalog; --")])
    sql,args=compile_plan(p,e)
    assert "DROP TABLE" not in sql
    assert store.query(sql,args)[0][0]==0
    with pytest.raises(ValueError):compile_plan(Plan(dataset_id=e["id"],operation="sum",column="read_csv('/etc/passwd')"),e)
    with pytest.raises(Exception):Plan(dataset_id=e["id"],operation="drop")
    with pytest.raises(Exception):
        with store.connection(True) as c:c.execute("SELECT * FROM read_csv('/etc/passwd')")
    with pytest.raises(Exception):
        with store.connection(True) as c:c.execute("DROP TABLE rag_catalog")

def test_json_nested_and_excel(tmp_path,monkeypatch):
    monkeypatch.setattr(settings(),"data_dir",tmp_path)
    f=tmp_path/"nested.json";f.write_text(json.dumps([{"id":"001","details":{"n":2},"arr":[1,2]},{"id":"002","details":{"n":3},"arr":None}]))
    d=doc(f,"json");store.index(f,d);e=store.catalog([d],Filters())[0]
    assert e["columns"]=={"id":"VARCHAR","details":"JSON","arr":"JSON"}
    p=Plan(dataset_id=e["id"],operation="lookup",conditions=[Condition(column="id",value="001")])
    rows=store.query(*compile_plan(p,e));assert json.loads(rows[0][2])=={"n":2}
    from openpyxl import Workbook
    f=tmp_path/"work.xlsx";w=Workbook();w.active.title="One";w.active.append(["x"]);w.active.append([2]);w.create_sheet("Two");w["Two"].append(["y"]);w["Two"].append([3]);w.save(f)
    d=doc(f,"xlsx");store.index(f,d);assert len(store.catalog([d],Filters(sheet_name="Two")))==1

def test_cache_and_rewrite():
    c=TTLCache();calls=[]
    fn=lambda:calls.append(1) or [1]
    v,hit=c.get_or_compute(("q","model1"),10,2,fn);assert not hit
    v.append(2)
    assert c.get_or_compute(("q","model1"),10,2,fn)==([1],True)
    assert not c.get_or_compute(("q","model2"),10,2,fn)[1]
    c.clear();assert not c.get_or_compute(("q","model1"),10,2,fn)[1]
    assert rewrite_reason("What is the standard lunch break?",[],{}) is None
    assert rewrite_reason("What about that?",[],{})
    assert rewrite_reason("What is the standard lunch break?",[1],{})

def test_visual_uncertainty_schema():
    with pytest.raises(ValueError):Value(series="a",label="b",value=42,certainty="unreadable")
    with pytest.raises(ValueError):Value(series="a",label="b",value=None,certainty="readable")
    assert Value(series="a",label="b",certainty="unreadable").value is None
    assert Visual(visual_type="chart",summary="title",uncertainty="unknown").values==[]

def test_exact_plan_scope_and_ambiguous(tmp_path,monkeypatch):
    from app.retrieval.structured_search import local_plans
    monkeypatch.setattr(settings(),"data_dir",tmp_path)
    f=tmp_path/"claims.csv";f.write_text("claim_id,approved_inr,status\nCLM-5002,300,Paid\n")
    d=doc(f);store.index(f,d);entries=store.catalog([d],Filters())
    p=local_plans("Is CLM-5002 paid?",entries)[0]
    assert store.query(*compile_plan(p,entries[0]))[0][0]==2
    assert not local_plans("Compare CLM-5002 and CLM-5003",entries)

def test_actual_complex_full_table_probes(tmp_path,monkeypatch):
    from app.retrieval.structured_search import natural_aggregate
    monkeypatch.setattr(settings(),"data_dir",tmp_path)
    root=Path(__file__).resolve().parents[2]/"data/evaluation/complex_sources"
    for name,question,expected in [
        ("expense_claims_2026.csv","Across the full expense claims CSV, what is the total approved INR amount for rows with status Paid?",42350),
        ("employee_registry_2026.csv","Across the full employee registry, count all confirmed full-time HR employees assigned to RJK.",8),
    ]:
        f=root/name;d=doc(f);store.index(f,d);e=store.catalog([d],Filters())[0]
        plan=natural_aggregate(question,[e])
        assert plan is not None
        assert store.query(*compile_plan(plan,e))[0][0]==expected

def test_vision_disabled_never_calls_provider(monkeypatch):
    from app.ingestion.vision import extract
    from PIL import Image
    monkeypatch.setattr(settings(),"vision_enabled",True)
    monkeypatch.setattr(settings(),"vision_external_approved",False)
    assert extract(Image.new("RGB",(10,10)),"some text") is None

def test_parallel_branches(monkeypatch):
    from app.retrieval import pipeline
    from threading import Barrier
    b=Barrier(2)
    def dense(*args):b.wait(2);return ["dense"],12
    def sparse(*args):b.wait(2);return ["sparse"]
    monkeypatch.setattr(pipeline.dense_search,"run",dense)
    monkeypatch.setattr(pipeline.sparse_search,"run",sparse)
    d,s=pipeline.parallel_branches("q",None,4)
    assert d[0]==(["dense"],12) and s[0]==["sparse"]

def test_guardrail_reuse_scoped(monkeypatch):
    from app.guardrails import service
    from app.observability.tracing import operation
    calls=[]
    monkeypatch.setattr(service,"_run_validator",lambda name,value,metadata=None:calls.append((name,value)) or True)
    with operation("test","query"):
        assert service.run_validator("injection","same")
        assert service.run_validator("injection","same")
        assert service.run_validator("toxicity","same")
    with operation("test","query"):
        assert service.run_validator("injection","same")
    assert len(calls)==3

def test_reference_normalization_preserves_source_identity():
    from app.evaluation.retrieval_metrics import matches
    from app.evaluation.schemas import Source
    ref=Source(file_name="policy.pdf",contains="24 working days",page_number=3)
    row={"file_name":"policy.pdf","content":"24\nworking\t days","page_number":3}
    assert matches(row,ref)
    assert not matches({**row,"file_name":"other.pdf"},ref)
    assert not matches({**row,"page_number":4},ref)

def test_vision_mocked_extraction_and_cache(monkeypatch):
    from app.ingestion import vision
    from PIL import Image
    from types import SimpleNamespace as NS
    s=settings()
    monkeypatch.setattr(s,"vision_enabled",True)
    monkeypatch.setattr(s,"vision_external_approved",True)
    monkeypatch.setattr(s,"guardrails_enabled",True)
    events=[]
    monkeypatch.setattr(vision.safety,"privacy",lambda text:events.append("privacy"))
    monkeypatch.setattr(vision.safety,"require",lambda name,text:events.append(name))
    payload={"visual_type":"chart","title":"Example","summary":"Two series","uncertainty":"B unclear",
        "values":[{"series":"A","label":"Q1","value":80,"certainty":"readable"},{"series":"B","label":"Q1","value":42,"certainty":"readable"}]}
    def mock_provider(*a,**kw):
        events.append("provider")
        return NS(choices=[NS(message=NS(content=json.dumps(payload)))])
    monkeypatch.setattr(vision,"provider_call",mock_provider)
    vision._cache.clear()
    im=Image.new("RGB",(20,20))
    result=vision.extract(im,"Chart value 80")
    assert [v.certainty for v in result.values]==["readable","approximate"]
    assert events[:3]==["privacy","injection","provider"]
    vision.extract(im,"Chart value 80")
    assert events.count("provider")==1 and events.count("privacy")==4
    def deny(text):raise ValueError("blocked")
    monkeypatch.setattr(vision.safety,"privacy",deny)
    with pytest.raises(ValueError):vision.extract(im,"blocked")
    assert events.count("provider")==1
