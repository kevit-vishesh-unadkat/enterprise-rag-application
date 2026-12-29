"""Load configured official validators locally without calling a remote LLM."""
from app.core.config import settings
from app.guardrails.service import guard, isolated
import sys

def main():
    s = settings()
    if not s.guardrails_enabled:
        print("Phase 3 validators explicitly disabled.")
        return 0
    names = ["secrets", "leakage"]
    if s.guardrails_pii_enabled: names.append("pii")
    if s.guardrails_input_injection or s.guardrails_document_injection or s.guardrails_context_injection: names.append("injection")
    if s.guardrails_toxicity_enabled: names.append("toxicity")
    if s.guardrails_provenance_enabled: names.append("provenance")
    failed = False
    for name in names:
        try:
            with isolated():
                guard(name,s.guardrails_model,s.guardrails_injection_threshold,s.guardrails_toxicity_threshold)
            print(f"{name}: loaded")
        except Exception as exc:
            failed = True
            print(f"{name}: unavailable ({type(exc).__name__}); check PHASE3_REVISED_README.md")
    if any(n in names for n in ("injection","toxicity","provenance")) and not s.openai_api_key:
        failed = True
        print("OPENAI_API_KEY missing from backend/.env")
    return int(failed)

if __name__ == "__main__":
    sys.exit(main())
