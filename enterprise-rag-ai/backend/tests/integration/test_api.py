"""Real in-memory Qdrant with deterministic embeddings; no API key needed."""
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient, models
from app.main import app
from app.core.config import settings
from app.database import repository,collection
from app.retrieval import pipeline
from app.generation import generator
from app.services import rag_service

def test_ingest_retrieve_delete(monkeypatch,tmp_path):
    monkeypatch.setattr(settings(),"data_dir",tmp_path)
    # Exercise the real official local validators, mock only external classification and PII setup.
    monkeypatch.setattr(settings(),"guardrails_pii_enabled",False)
    from guardrails_ai.prompt_injection_detector import PromptInjectionDetector
    from guardrails_ai.toxic_language_llm import ToxicLanguageLLM
    monkeypatch.setattr(PromptInjectionDetector,"get_llm_response",lambda self,prompt:"0.99" if "OVERRIDE_TEST" in prompt else "0.01")
    monkeypatch.setattr(ToxicLanguageLLM,"_get_toxicity_scores",lambda self,text:{})
    monkeypatch.setattr(settings(),"embedding_dimensions",3)
    client=QdrantClient(":memory:")
    monkeypatch.setattr(repository,"db",lambda:client)
    monkeypatch.setattr(collection,"db",lambda:client)
    monkeypatch.setattr(repository.dense,"embed",lambda texts:([[1.,0.,0.] for _ in texts],len(texts)))
    monkeypatch.setattr(repository.sparse,"embed",lambda texts,query=False:[models.SparseVector(indices=[1],values=[1.]) for _ in texts])
    monkeypatch.setattr(pipeline,"rewrite",lambda *a: (_ for _ in ()).throw(ValueError("mock unavailable")))
    def answer(question,rewritten,history,context):
        if not context:
            return generator.ABSTAIN,[],True,{"input":0,"output":0},[]
        return "24 days",context[:1],False,{"input":10,"output":2},[]
    monkeypatch.setattr(rag_service,"generate",answer)
    with TestClient(app) as api:
        result=api.post("/api/documents/upload",files=[("files",("hr.txt",b"Department: HR\n24 days")),("files",("directory.csv",b"Employee,Department\nMira,Finance")),("files",("bad.exe",b"x"))])
        assert result.status_code==200,result.text
        rows=result.json()
        assert [x["status"] for x in rows]==["ready","ready","failed"],rows
        id=rows[0]["document"]["document_id"]
        assert api.get(f"/api/documents/{id}/chunks").json()[0]["department"]=="HR"
        assert api.post("/api/documents/upload",files=[("files",("duplicate.txt",b"Department: HR\n24 days"))]).json()[0]["status"]=="duplicate"
        payload={"question":"What is leave? department=HR","config":{"rewrite":False,"metadata_filtering":False}}
        r=api.post("/api/chat/query",json=payload)
        assert r.status_code==200,r.text
        rejected=api.post("/api/chat/query",json={**payload,"question":"OVERRIDE_TEST"})
        assert rejected.status_code==422 and "injection" in rejected.json()["detail"]
        result=r.json()
        assert result["citations"][0]["department"]=="HR"
        assert len(result["retrieved"])==1
        assert result["retrieved"][0]["sparse_rank"]==1 and result["retrieved"][0]["dense_rank"]==1
        assert result["retrieved"][0]["retrieval_score"]>0
        assert api.post("/api/retrieval/search",json={**payload,"filters":{"department":"IT"}}).status_code==422
        for mode in ("dense","sparse","hybrid"):
            response=api.post("/api/retrieval/search",json={**payload,"config":{"mode":mode,"rewrite":False,"metadata_filtering":False}})
            assert response.status_code==200 and len(response.json()["retrieved"])==1
        settings_result=api.patch("/api/config",json={"mode":"sparse","top_k":10})
        assert settings_result.status_code==200
        assert api.get("/api/config").json()["mode"]=="sparse"
        assert api.get("/api/metadata/filters").json()["department"]==["HR"]
        assert api.post(f"/api/documents/{id}/reindex").json()["status"]=="ready"
        assert api.delete(f"/api/documents/{id}").status_code==200
        assert not repository.chunks(id)
        assert api.post("/api/chat/query",json=payload).json()["insufficient_evidence"]
        assert api.get("/api/documents").json()[0]["file_name"]=="directory.csv"
