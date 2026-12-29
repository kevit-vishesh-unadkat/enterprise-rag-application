from math import log2
import unicodedata

def normalize(text):return " ".join(unicodedata.normalize("NFKC",text).casefold().split())

def get(row,k):return row.get(k) if isinstance(row,dict) else getattr(row,k,None)

def matches(row,source,location=True):
    if get(row,"file_name")!=source.file_name or normalize(source.contains) not in normalize(get(row,"content") or ""):return False
    if not location:return True
    for field in ("page_number","row_number","row_end","section","department","version","sheet_name","chunk_id"):
        expected=getattr(source,field,None)
        if expected is not None and get(row,field)!=expected:return False
    return True

def ranking(rows,sources,k):
    """Closed-world selector labels: unseen selectors count as no credit, not factual irrelevance.
    Each reference selector credited only once; multiple matches in one chunk count toward recall.
    Precision denominator K (missing results are misses); AP uses found relevant positions.
    """
    if not sources or k<1:return {n:None for n in ("precision_at_k","recall_at_k","hit_rate_at_k","mrr","ndcg_at_k","context_precision")}
    seen=set(); rel=[]; gains=[]
    for row in rows[:k]:
        indices={i for i,ref in enumerate(sources) if matches(row,ref)}-seen
        seen.update(indices)
        rel.append(int(bool(indices)))
        gains.append(max((sources[i].grade for i in indices),default=0))
    hits=sum(rel)
    dcg=sum((2**v-1)/log2(i+2) for i,v in enumerate(gains))
    ideal=sum((2**v-1)/log2(i+2) for i,v in enumerate(sorted([s.grade for s in sources],reverse=True)[:k]))
    return {"precision_at_k":hits/k,"recall_at_k":len(seen)/len(sources),"hit_rate_at_k":float(hits>0),
            "mrr":next((1/(i+1) for i,v in enumerate(rel) if v),0.0),
            "ndcg_at_k":min(1,dcg/ideal) if ideal else None,
            "context_precision":sum(sum(rel[:i+1])/(i+1) for i,v in enumerate(rel) if v)/hits if hits else 0.0}

def context_recall(rows,sources):
    return sum(any(matches(r,s) for r in rows) for s in sources)/len(sources) if sources else None
