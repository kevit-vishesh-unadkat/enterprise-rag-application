# EnterpriseRAG AI — Phase 3 revised

This distribution starts from the original Phase 2 codebase (including Phase 1).
It replaces the previous Phase 3's custom validators, custom guardrail judges,
guardrail spans and guardrail-specific Langfuse scores with official,
separately packaged Guardrails AI validators. React, API request/response models,
citations, Phase 2 tracing/evaluation, Qdrant collection and SQLite catalog are preserved.

## Ubuntu setup / upgrade

Stop your old backend and frontend first. Back up the old backend/.env, backend/data,
and Qdrant volume. Extract this ZIP into a new directory. Copy the existing .env
and data/catalog/uploads into the new backend directory if you need existing
documents; preserve the matching Qdrant collection and Compose volume. Do not
delete Docker volumes. If Qdrant already runs at 127.0.0.1:6333, reuse that instance;
don't start a second container on the same port. Run Docker Compose from the
directory containing docker-compose.yml only if Qdrant is not running.

From the new project root:

    sudo apt install -y tesseract-ocr tesseract-ocr-eng
    uv python install 3.11
    docker compose ps
    # If no existing Qdrant is running:
    docker compose up -d qdrant
    cd backend
    cp -n .env.example .env
    uv sync --locked

Set OPENAI_API_KEY in backend/.env, along with your existing LANGFUSE_PUBLIC_KEY,
LANGFUSE_SECRET_KEY, LANGFUSE_BASE_URL and QDRANT_URL. Merge the new guardrail
settings from .env.example rather than replacing credentials. Set APP_VERSION=phase-3-revised.
Keep OBSERVABILITY_ENABLED=true and EVALUATION_ENABLED=true to use Phase 2
Langfuse traces and RAG evaluation. See PHASE2_README.md for dashboard and
evaluation settings. Keep TRACE_CONTENT_ENABLED=false for private documents.

The official DetectPII package uses local Microsoft Presidio + English spaCy
model. Install its model once after uv sync (this is a substantial model download):

    uv pip install --python .venv/bin/python https://github.com/explosion/spacy-models/releases/download/en_core_web_lg-3.8.0/en_core_web_lg-3.8.0-py3-none-any.whl
    uv run --no-sync python -m nltk.downloader punkt punkt_tab
    uv run --no-sync python -m scripts.check_guardrails

If you run an exact uv sync again, reinstall the separately downloaded model
if removed. The optional model is not bundled in the ZIP. The preflight makes
no real OpenAI classification requests.

    uv run --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000

In another terminal, from project root:

    cd frontend
    npm ci
    npm run dev

Open http://localhost:5173. Upload the sample documents and ask ordinary
policy questions. For existing documents, reindex from Documents if you
want new ingestion checks applied to the old files (reindex changes availability
temporarily; back up first).

## Official validators and policy

| Official package / class | Application boundary | Default |
| --- | --- | --- |
| guardrails-ai-prompt-injection-detector / PromptInjectionDetector | Input, rewritten question, parsed document text, final context; official prompt also covers common jailbreak attempts | On |
| guardrails-ai-secrets-present / SecretsPresent | Input, parsed document, candidates, answer | On |
| guardrails-ai-detect-pii / DetectPII | Same, local Presidio | On |
| guardrails-ai-toxic-language-llm / ToxicLanguageLLM | User query/history | On |
| guardrails-ai-detect-system-prompt-leakage / DetectSystemPromptLeakage | Answer, compared with actual generator system prompt | On |
| guardrails-ai-provenance-llm / ProvenanceLLM | Optional answer groundedness against exact supplied context | Off; extra dependency, unverified live |

No custom Guardrails Validator subclasses, register_validator decorators, regex
security detectors or app-written LLM guardrail prompts are added. The original
Phase 1 file signature checks, citation schema validation, and Phase 2 telemetry
privacy redaction/evaluation remain; these are not custom Phase 3 guardrails.

PII is restricted by default to email, phone, credit-card, US SSN and IBAN
recognizers; it does not mask names, policy dates, employee IDs or all forms of
PII. This is an explicit choice to preserve enterprise policy data. Documents
that fail are marked failed and not indexed; original uploaded bytes remain in
the local catalog and can be deleted. There is no malware scanner or full DLP
product. A confirmed rejection returns a readable 422 detail, not a fake
insufficient-evidence response. Validator exceptions or vendor-reported invalid
classifier responses return 503 instead of silently passing, except ingestion
reports failure per file. Validation is not infallible. The LLM-backed vendor
checks send the relevant text to OpenAI; use approved data only. Sensitive text
is checked locally before remote guardrail calls. Documents are checked in
bounded batches, so very large uploads take additional time; no guarantee that
split/obfuscated attacks are detected. Existing data must be reindexed to rerun
ingestion checks. The selected context is checked again before answer generation.
A single flagged batch blocks the operation; there is no automatic rewriting.

Optional hard groundedness is **off** to avoid reproducing the old blanket
"insufficient evidence" issue. Phase 1 generation/citations and Phase 2 faithfulness
and other enabled evaluation metrics continue to run. If you explicitly want
the official provenance checker, install the large optional dependency set:

    uv sync --locked --extra provenance
    # Reinstall spaCy model as needed; see above.
    # Set GUARDRAILS_PROVENANCE_ENABLED=true in .env, restart backend.

The separately published QA relevance validator was incompatible with pinned
framework during import verification; it is not installed and there is no
replacement custom context-relevance guard. Existing retrieval ranking and Phase 2
context relevance evaluation remain. No separate jailbreak model is installed;
the official injection detector covers many jailbreak-style patterns. Optional
CrossEncoder reranking still uses the original `--extra rerank` installation.

## Langfuse behavior

All Phase 2 RAG/ingestion traces and evaluations remain. No new guardrails-specific
span, score or usage event is exported. Guardrails SDK tracing and Hub telemetry
are disabled, and checks execute under an isolated, suppressed OpenTelemetry context.
Previous dashboard data is not deleted. Root request status and wall-clock latency
still reflect the whole request, including guardrail work; individual guardrail
latency, usage and cost are intentionally excluded from instrumented model totals.
The previous AWS exporter endpoint is not used for guardrail events.

## Troubleshooting

- **503 Safety validator unavailable**: run scripts.check_guardrails and inspect
  the backend warning for the validator name; verify key, network and local model.
- **422 Content withheld ...**: an official validator rejected content.
  Other FastAPI 422 responses may be schema validation or conflicting filters.
  Do not blindly disable security in production.
- For local development on synthetic data only, individual checks may be explicitly
  disabled using the GUARDRAILS_* settings in .env.example. For a temporary Phase 2
  baseline, GUARDRAILS_ENABLED=false; restart. This disables all Phase 3 protection.
- For actual lack of evidence / invalid generation citations, normal Phase 1
  abstention is preserved. Guardrail infrastructure errors are not presented as
  unsupported answers.
