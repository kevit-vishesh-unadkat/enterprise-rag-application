import argparse
from datetime import datetime,timezone
from app.core.config import RetrievalConfig,settings
from app.evaluation.offline import execute

def parser():
    p=argparse.ArgumentParser(description="Publish synthetic golden dataset and run Langfuse evaluation.")
    p.add_argument("--suite",choices=["sample","complex","phase4"],default="sample")
    p.add_argument("--run-name",default="evaluation-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S"))
    p.add_argument("--limit",type=int)
    p.add_argument("--mode",choices=["dense","sparse","hybrid"],default="hybrid")
    p.add_argument("--top-k",type=int,default=20)
    p.add_argument("--final-top-n",type=int,default=5)
    p.add_argument("--rerank",action="store_true")
    p.add_argument("--no-rewrite",action="store_true")
    p.add_argument("--no-filter",action="store_true")
    p.add_argument("--no-judge",action="store_true")
    p.add_argument("--include-probes",action="store_true")
    p.add_argument("--model")
    return p

def main():
    p=parser();a=p.parse_args()
    if a.limit is not None and a.limit<1:p.error("--limit must be positive")
    if a.model:settings().openai_model=a.model
    config=RetrievalConfig(mode=a.mode,top_k=a.top_k,final_top_n=a.final_top_n,rerank=a.rerank,rewrite=not a.no_rewrite,metadata_filtering=not a.no_filter)
    raise SystemExit(bool(execute(a.suite,config,a.run_name,a.limit,not a.no_judge,a.include_probes)))
if __name__=="__main__":main()
