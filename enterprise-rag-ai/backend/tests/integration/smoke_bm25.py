"""Optional real FastEmbed + persisted local Qdrant smoke; run from backend:
uv run python -m tests.integration.smoke_bm25 (or uv run python tests/integration/smoke_bm25.py with PYTHONPATH=.)
Downloads BM25 assets if not cached. No OpenAI key needed.
"""
from tempfile import TemporaryDirectory
from qdrant_client import QdrantClient, models
from app.embeddings.sparse import embed

def main():
    with TemporaryDirectory() as path:
        c=QdrantClient(path=path)
        c.create_collection("test",vectors_config={"dense":models.VectorParams(size=3,distance=models.Distance.COSINE)},sparse_vectors_config={"sparse":models.SparseVectorParams(modifier=models.Modifier.IDF)})
        docs=embed(["annual leave is 24 days","laptop warranty 36 months"])
        c.upsert("test",points=[models.PointStruct(id=i+1,vector={"dense":[1.0,0.0,0.0],"sparse":v},payload={"department":"HR" if i==0 else "IT"}) for i,v in enumerate(docs)])
        c.close()
        c=QdrantClient(path=path)
        query=embed(["annual leave"],query=True)[0]
        results=c.query_points("test",query=query,using="sparse",query_filter=models.Filter(must=[models.FieldCondition(key="department",match=models.MatchValue(value="HR"))])).points
        assert len(results)==1 and results[0].id==1
        assert c.retrieve("test",ids=[1],with_vectors=True)[0].vector.keys()=={"dense","sparse"}
        c.close()
    print("Real BM25 + named vectors + filtered local Qdrant disk reopen: PASS")

if __name__=="__main__":
    main()
