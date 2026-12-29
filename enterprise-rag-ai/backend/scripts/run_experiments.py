from scripts.run_evaluation import parser
from app.core.config import RetrievalConfig,settings
from app.evaluation.offline import execute

def main():
    p=parser()
    p.add_argument("--group",choices=["strategy","top-k","rerank","rewrite","filter","context","model","all"],default="strategy")
    p.add_argument("--models",nargs="+",default=[])
    a=p.parse_args()
    if a.limit is not None and a.limit<1:p.error("--limit must be positive")
    if a.model:settings().openai_model=a.model
    base=RetrievalConfig(mode=a.mode,top_k=a.top_k,final_top_n=a.final_top_n,rerank=a.rerank,rewrite=not a.no_rewrite,metadata_filtering=not a.no_filter)
    groups={
        "strategy":[{"mode":m} for m in ("dense","sparse","hybrid")],
        "top-k":[{"top_k":k,"final_top_n":min(base.final_top_n,k)} for k in (5,10,20,30)],
        "rerank":[{"rerank":v} for v in (False,True)],
        "rewrite":[{"rewrite":v} for v in (False,True)],
        "filter":[{"metadata_filtering":v} for v in (False,True)],
        "context":[{"final_top_n":n,"top_k":max(base.top_k,n)} for n in (3,5,10)],
        "model":[{"model":m} for m in a.models]}
    original=settings().openai_model;failures=0
    for group in (groups if a.group=="all" else [a.group]):
        for changes in groups[group]:
            settings().openai_model=changes.get("model",original)
            config=RetrievalConfig.model_validate({**base.model_dump(),**{k:v for k,v in changes.items() if k!="model"}})
            label="-".join(f"{k}={v}" for k,v in changes.items())
            failures+=execute(a.suite,config,f"{a.run_name}-{group}-{label}",a.limit,not a.no_judge,a.include_probes)
    raise SystemExit(bool(failures))
if __name__=="__main__":main()
