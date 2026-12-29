from app.core.config import settings

def prices(kind):
    s=settings()
    if kind=="embedding":
        return {"input":s.embedding_price_per_million}
    if kind=="evaluation":
        return {"input":s.evaluator_input_price_per_million,"output":s.evaluator_output_price_per_million}
    return {"input":s.input_price_per_million,"output":s.output_price_per_million}

def usage_details(usage):
    if usage is None: return None
    # Provider reported tokens, rather than tokenizer guesses.
    def read(k): return getattr(usage,k,None)
    i,o,total=read("prompt_tokens"),read("completion_tokens"),read("total_tokens")
    return {k:v for k,v in {"input":i,"output":o,"total":total}.items() if isinstance(v,int)}

def estimated_cost(usage,kind):
    if not usage: return None
    rates=prices(kind);out={}
    for k,price in rates.items():
        n=usage.get(k)
        if n is None or price is None: return None
        out[k]=n*price/1_000_000
    out["total"]=sum(out.values())
    return out

def summarize(calls):
    cost=[x.get("cost") for x in calls]
    # Zero only means a known absence of calls, not an unknown price or failed provider call.
    return {"api_calls":len(calls),"known_cost_usd":sum(x["total"] for x in cost if x is not None),
            "estimated_cost_usd":sum(x["total"] for x in cost) if all(x is not None for x in cost) else None,
            "unknown_cost_calls":sum(x is None for x in cost),
            "input_tokens":sum(x.get("usage",{}).get("input",0) for x in calls) if all(x.get("usage") is not None and "input" in x["usage"] for x in calls) else None,
            "output_tokens":sum(x.get("usage",{}).get("output",0) for x in calls) if all(x.get("usage") is not None and ("output" in x["usage"] or x["kind"]=="embedding") for x in calls) else None,
            "total_tokens":sum(x.get("usage",{}).get("total",0) for x in calls) if all(x.get("usage") is not None and "total" in x["usage"] for x in calls) else None}
