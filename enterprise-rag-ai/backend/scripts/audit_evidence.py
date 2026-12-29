"""Read-only reference selector availability audit; no generation or embedding calls."""
import argparse
from app.evaluation.datasets import load
from app.evaluation.retrieval_metrics import matches
from app.services.document_service import list_docs
from app.database.repository import chunks
from app.observability.tracing import operation,score
from app.observability.client import flush

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--suite",choices=["sample","complex","phase4"],default="complex")
    a=p.parse_args()
    docs=[d for d in list_docs() if d.status=="ready"]
    rows=[row for doc in docs for row in chunks(doc.document_id)]
    items=load(a.suite,True)
    total=found=0
    with operation("enterprise-rag-reference-audit","evaluation",{"suite":a.suite,"document_count":len(docs),"chunk_count":len(rows)}) as run:
        for item in items:
            for ref in item.sources:
                total+=1
                eligible=[r for r in rows if r.get("file_name")==ref.file_name]
                valid=any(matches(r,ref) for r in eligible)
                found+=int(valid)
                if not valid:
                    print(f"{item.id}: {'reference filename missing' if not eligible else 'reference locator/content mismatch'}")
        score(run.trace_id,"reference_selector_coverage",found/total if total else None,comment=f"matched={found}; selectors={total}")
    flush()
    print("Audit complete; unresolved references listed above.")

if __name__=="__main__":main()
