"""Application wiring for official Guardrails AI validators only.

No custom validators, scoring prompts, Langfuse observations or score exports.
"""
import logging
from time import perf_counter
from hashlib import sha256
import os
from contextlib import contextmanager
from functools import lru_cache
from threading import RLock
from fastapi import HTTPException
from app.core.config import settings

log = logging.getLogger(__name__)
_lock = RLock()

@contextmanager
def isolated():
    from opentelemetry import context
    token = context.attach(context.set_value(context._SUPPRESS_INSTRUMENTATION_KEY, True, context.Context()))
    try:
        yield
    finally:
        context.detach(token)

@lru_cache(maxsize=16)
def guard(name, model, injection_threshold, toxicity_threshold):
    # Do not initialize the SDK or import LiteLLM inside a Langfuse context.
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    from guardrails import Guard
    from guardrails.settings import settings as sdk
    import litellm
    sdk.disable_tracing = True
    sdk.use_server = False
    sdk.rc.enable_metrics = False
    litellm.telemetry = False
    litellm.request_timeout = 45
    litellm.num_retries = 0
    if settings().openai_api_key:
        os.environ["OPENAI_API_KEY"] = settings().openai_api_key
    g = Guard()
    g.configure(allow_metrics_collection=False, num_reasks=0)
    sdk.rc.enable_metrics = False
    if name == "injection":
        from guardrails_ai.prompt_injection_detector import PromptInjectionDetector
        v = PromptInjectionDetector(llm_callable=model, threshold=injection_threshold, on_fail="noop")
    elif name == "secrets":
        from guardrails_ai.secrets_present import SecretsPresent
        v = SecretsPresent(on_fail="noop")
    elif name == "pii":
        import spacy
        if not spacy.util.is_package("en_core_web_lg"):
            raise RuntimeError("Install en_core_web_lg (see README)")
        from guardrails_ai.detect_pii import DetectPII
        v = DetectPII(pii_entities=["EMAIL_ADDRESS","PHONE_NUMBER","CREDIT_CARD","US_SSN","IBAN_CODE"], use_local=True, on_fail="noop")
    elif name == "toxicity":
        from guardrails_ai.toxic_language_llm import ToxicLanguageLLM
        v = ToxicLanguageLLM(model=model, threshold=toxicity_threshold, validation_method="full", on_fail="noop")
    elif name == "leakage":
        from guardrails_ai.detect_system_prompt_leakage import DetectSystemPromptLeakage
        from app.generation.generator import SYSTEM_PROMPT
        v = DetectSystemPromptLeakage(system_prompt=SYSTEM_PROMPT, threshold=80, on_fail="noop")
    elif name == "provenance":
        from guardrails_ai.provenance_llm import ProvenanceLLM
        v = ProvenanceLLM(llm_callable=model, validation_method="full", on_fail="noop")
    else:
        raise ValueError("Unknown official validator")
    return g.use(v)

def _run_validator(name, value, metadata=None):
    """Return the SDK's own decision, keeping validator output out of logs."""
    if not value.strip():
        return True
    s = settings()
    try:
        with _lock, isolated():
            g = guard(name, s.guardrails_model, s.guardrails_injection_threshold, s.guardrails_toxicity_threshold)
            try:
                outcome = g.validate(value + "\n" if name == "secrets" else value, metadata=metadata or {}, num_reasks=0)
            finally:
                g.history.clear()
            if outcome.validation_passed:
                return True
            # Distinguish vendor-reported malformed classifier output from violations.
            summaries = getattr(outcome, "validation_summaries", None) or []
            messages = " ".join(str(getattr(x, "failure_reason", "")) for x in summaries).lower()
            if "invalid numeric response" in messages or "invalid response" in messages or "toxicity detection failed" in messages or "could not parse" in messages or "error evaluating" in messages or getattr(outcome,"error",None):
                raise RuntimeError("Validator returned invalid result")
            return False
    except Exception as exc:
        log.warning("Official validator %s unavailable (%s)", name, type(exc).__name__)
        raise HTTPException(503, "Safety validator unavailable. Verify backend credentials and validator setup.") from None

def run_validator(name,value,metadata=None):
    from app.observability.tracing import current
    run=current()
    start=perf_counter()
    # Only successful identical checks within the same request; never cross-request.
    # Provenance carries callable metadata and must execute every time.
    key=(name,sha256(value.encode()).hexdigest()) if not metadata and settings().guardrails_reuse_checks else None
    checked=run.details.setdefault("_validated",set()) if run else set()
    if key is not None and key in checked:
        if run:run.details["guardrail_duplicate_checks_saved"]=run.details.get("guardrail_duplicate_checks_saved",0)+1
        return True
    try:
        passed=_run_validator(name,value,metadata)
        if passed and key is not None:checked.add(key)
        return passed
    finally:
        if run:
            run.details["guardrail_wall_ms"]=run.details.get("guardrail_wall_ms",0)+(perf_counter()-start)*1000
            run.details["guardrail_checks"]=run.details.get("guardrail_checks",0)+1
            kind="remote" if name in ("injection","toxicity","provenance") else "local"
            label="guardrail_"+kind+"_validation_ms"
            run.details[label]=run.details.get(label,0)+(perf_counter()-start)*1000


def require(name, text, metadata=None):
    if not run_validator(name, text, metadata):
        raise HTTPException(422, "Content withheld by safety validation (" + name + ").")

def privacy(text):
    require("secrets", text)
    if settings().guardrails_pii_enabled:
        require("pii", text)

def batches(texts, limit=6000):
    """Only split transport payloads; no heuristic security decisions."""
    batch = ""
    for text in texts:
        for i in range(0, len(text), limit):
            part = text[i:i+limit]
            if batch and len(batch)+len(part)+1 > limit:
                yield batch
                batch = ""
            batch += ("\n" if batch else "") + part
    if batch:
        yield batch

def screen_input(request):
    s = settings()
    if not s.guardrails_enabled:
        return
    parts = [request.question, *(m.content for m in request.history),
             *(str(v) for k,v in request.filters.model_dump(exclude_none=True).items() if k != "document_id")]
    for text in batches(parts):
        privacy(text)
        if s.guardrails_input_injection:
            require("injection", text)
        if s.guardrails_toxicity_enabled:
            require("toxicity", text)

def screen_derived(query, keywords, filters):
    if settings().guardrails_enabled:
        privacy("\n".join([query, *keywords, *(str(v) for k,v in filters.model_dump(exclude_none=True).items() if k != "document_id")]))
        if settings().guardrails_input_injection:
            require("injection", query)

def screen_document(blocks, document):
    s = settings()
    if not s.guardrails_enabled:
        return
    parts = [document.file_name, *(str(v) for v in document.metadata.model_dump(exclude_none=True).values()), *(b.content for b in blocks)]
    for text in batches(parts):
        privacy(text)
        if s.guardrails_document_injection:
            require("injection", text)

def row_text(h):
    d = h if isinstance(h,dict) else h.model_dump()
    return "\n".join(str(d[k]) for k in ("file_name","section","department","category","version","sheet_name","content") if d.get(k))

def screen_candidates(rows):
    if not settings().guardrails_enabled:
        return
    for text in batches(row_text(h) for h in rows):
        privacy(text)

def screen_context(rows):
    if settings().guardrails_enabled and settings().guardrails_context_injection:
        for text in batches(h.content for h in rows):
            require("injection", text)

def screen_output(answer, rows):
    s = settings()
    if not s.guardrails_enabled:
        return
    privacy(answer)
    require("leakage", answer)
    if s.guardrails_provenance_enabled:
        # The grounds are exactly the chunks supplied to generation, not a new search.
        sources = [h.content for h in rows]
        require("provenance", answer, {"query_function": lambda text,k: sources, "pass_on_invalid":False})
