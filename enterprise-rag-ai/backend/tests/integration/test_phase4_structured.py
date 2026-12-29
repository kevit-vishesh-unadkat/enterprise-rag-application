from fastapi.testclient import TestClient
from qdrant_client import QdrantClient,models
from app.main import app
from app.core.config import settings
from app.database import repository,collection,structured_store
from app.services import rag_service
from app.retrieval import pipeline
from app.generation import generator

def test_structured_api_lifecycle(monkeypatch,tmp_path):
    s=settings()
    monkeypatch.setattr(s,"data_dir",tmp_path)
    monkeypatch.setattr(s,"guardrails_enabled",False) # storage/retrieval integration; security tested separately
    monkeypatch.setattr(s,"embedding_dimensions",3)
    q=QdrantClient(":memory:")
    monkeypatch.setattr(repository,"db",lambda:q)
    monkeypatch.setattr(collection,"db",lambda:q)
    monkeypatch.setattr(repository.dense,"embed",lambda texts:([[1.,0.,0.] for _ in texts],len(texts)))
    monkeypatch.setattr(repository.sparse,"embed",lambda texts,query=False:[models.SparseVector(indices=[1],values=[1.]) for _ in texts])
    monkeypatch.setattr(pipeline.dense_search,"run",lambda *a:(_ for _ in ()).throw(AssertionError("aggregate must not use semantic top-k")))
    def generation(question,rewritten,history,context):
        if not context:return generator.ABSTAIN,[],True,{},[]
        return "30",context,False,{},[]
    monkeypatch.setattr(rag_service,"generate",generation)
    with TestClient(app) as api:
        r=api.post("/api/documents/upload",files=[("files",("claims.csv",b"claim_id,status,amount\nCLM-1,Paid,10\nCLM-2,Paid,20\nCLM-3,Open,100"))])
        assert r.json()[0]["status"]=="ready",r.text
        did=r.json()[0]["document"]["document_id"]
        req={"question":"sum amount in claims.csv where status = Paid","config":{"rewrite":False,"metadata_filtering":False}}
        r=api.post("/api/chat/query",json=req)
        assert r.status_code==200,r.text
        assert r.json()["citations"][0]["extraction_method"]=="duckdb_aggregate"
        assert '"result": 30' in r.json()["citations"][0]["content"]
        assert r.json()["citations"][0]["dense_score"] is None
        assert api.post(f"/api/documents/{did}/reindex").json()["status"]=="ready"
        assert api.delete(f"/api/documents/{did}").status_code==200
        assert api.post("/api/chat/query",json=req).json()["insufficient_evidence"]
