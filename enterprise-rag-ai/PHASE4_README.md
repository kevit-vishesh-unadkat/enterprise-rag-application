# Phase 4 — performance, structured retrieval and selective vision

This increment is based on revised Phase 3, not a rewrite. React files, public request/response models, Qdrant schema, previous datasets and tests are retained. DuckDB 1.4.3 is pinned in uv.lock. SQLite remains the lifecycle authority. See PHASE4_VALIDATION.md for results and outstanding acceptance items.

## Install / migrate (Ubuntu, Python 3.11, uv)

1. Stop the old backend. Back up backend/.env, backend/data (including uploads and catalog.sqlite3), and Qdrant snapshots/volume. Do not delete the Qdrant volume. Keep your Phase 3 source archive.
2. Extract the ZIP into staging. Copy updated project source over the existing directory, or copy your original .env and backend/data into the new directory (keep the bundled data/evaluation and samples). Do not run two backends against a shared catalog. Reuse the old Compose project name and volume; inspect docker context ls, docker ps and docker compose ls. If port 6333 is occupied by your intended Qdrant instance, reuse it.
3. From project root: docker compose up -d (only if Qdrant is not already running). From backend: uv sync --locked. Install Tesseract and the Phase 3 Presidio spaCy model per PHASE3_REVISED_README.md. Reranking and optional provenance keep their existing extras; use uv sync --locked --extra rerank or --extra provenance as needed. Merge new .env.example variables into your existing .env and set APP_VERSION=phase-4.
4. Existing structured records do not automatically migrate. With backend stopped, execute:

       uv run python -m scripts.fix_source_names
       uv run python -m scripts.fix_source_names --apply
       uv run python -m scripts.backfill_structured
       uv run python -m scripts.backfill_structured --apply
       uv run python -m scripts.audit_evidence --suite complex

   Review dry-run output before applying changes. Name repair uses exact bundled source hashes, not guesses. Backfill verifies uploaded hash and screens ingestion content before building DuckDB tables; no re-embedding. Unknown filenames must be resolved from trusted originals. Audit checks corpus coverage, not retrieval quality.
5. Backend: uv run uvicorn app.main:app --reload (one worker for embedded DuckDB).
   Frontend: npm ci && npm run dev. Open localhost:5173.

For fresh installs upload source documents (not golden JSONL) from backend/data/samples or backend/data/evaluation/complex_sources using original filenames and exact metadata from complex_upload_manifest.csv. Leave document department blank for mixed employee registries. Metadata filters are not authorization.

## Structured data

DuckDB persists at backend/data/structured.duckdb (respects DATA_DIR). CSV, Excel sheets and JSON top-level records have typed columns, original document/sha/version, stable dataset IDs and row numbers. Nested objects/arrays remain JSON; no implicit flattening or joins. Dates, integers and decimals inferred conservatively; duplicates retained. Column labels quoted; values parameterized. Only allowlisted operations and catalog datasets are generated; arbitrary SQL, multiple statements and external IO are not enabled. Read-only execution caps results, memory, threads, timeout and lock wait. Ready status gates reads; transactions stage data before publication. Failed/pending docs excluded; retry/reindex or delete to reconcile. Cross-store writes are not atomic; concurrent multi-process writes unsupported.

Examples:
- Is CLM-5002 paid, and what is its approved amount?
- What is AN-1002's annual leave allowance in 2026? (registry + vector policy evidence)
- sum approved_inr in expense_claims_2026.csv where status = Paid
- count rows in expense_claims_2026.csv
- sum approved_inr in expense_claims_2026.csv group by status
- Across the full expense claims CSV, what is the total approved INR amount for rows with status Paid? (42,350 INR)
- Across the full employee registry, count all confirmed full-time HR employees assigned to RJK. (8)

Explicit grammar: count rows / sum / average / min / max COLUMN in SOURCE_FILENAME, optional where column = value [and ...], optional group by column. Use row_department or row_version to distinguish row predicates from document-level department/version filters. For multiple Excel sheets use existing sheet_name filter. Optional STRUCTURED_LLM_PLAN=true accepts typed plans but model interpretation of all constraints is not certified; leave off for strict deterministic operation. Unsupported full-dataset requests abstain rather than compute from Top-K. Ambiguous lookups can fall back to semantic retrieval. No new auth layer.

Aggregates cite stable evidence IDs linked to document SHA, operation, filters, grouping, matching count and row-ID bounds. No fabricated vector scores/page numbers or claims that a sampled row proves an aggregate. Complete aggregate evidence exceeding context budget is withheld.

## Vision ingestion — opt-in

    VISION_ENABLED=true
    VISION_EXTERNAL_APPROVED=true
    VISION_MODEL=gpt-4.1-mini

Set approval flag only for reviewed authorized data. OCR is screened before external transmission, descriptions afterward (including cache hits); OCR cannot certify pixels are free of sensitive content. Use local OCR for confidential/unreviewed images. Vision runs primarily during ingestion/reindex for standalone visual candidates and selected embedded PDF figures; native parsing retained. Values typed and labeled readable/approximate/unreadable. OCR-uncorroborated numbers downgraded to approximate, but OCR token match is not full numerical verification. Original visual retained. No synthetic PDF page for standalone images. Reindex only affected documents via Documents page after backup. Bounded process-local cache includes image/OCR hash, model/schema/policy settings; no live query-time vision. Structured chart values are not promoted to exact DuckDB numbers without independent verification. DOCX embedded figures and comprehensive visual region detection are not implemented.

## Query latency and guardrails

Clear queries skip remote rewriting; explicit filters enforced. Reference/ambiguity gates can use combined rewrite/filter call with smaller configurable model; one recovery if skipped rewrite left no context. Dense/sparse branches run concurrently with bounded worker capacity and identical filters, retaining actual branch scores. Bounded TTL single-flight embedding cache invalidates on document changes. No cached answers. Optional ADAPTIVE_TOP_K=true adjusts default K for unconfigured requests only; off until measured. Structured-only bypasses vector retrieval/reranking. Explicit rerank on semantic/mixed search remains honored.

Official revised Phase 3 validators/actions retained. Successful identical checks reused only within same trace, and unchanged already-screened derived queries avoid redundant checks. No cross-request security cache. No new guardrail-specific observations; aggregate timing/check counts in root metadata. Original optional provenance flag unchanged. Revised baseline did not independently implement all 15 requested rails (e.g. separate jailbreak classifier, calibrated relevance classifier, mandatory provenance). Do not claim 15 independent enforced rails. Local classifier replacements, independent concurrent validators, stronger-validator escalation and hallucination/groundedness equivalence are NOT accepted/validated; official remote validators retained rather than introducing untested replacements. Do not disable security to hit latency targets.

## Langfuse and evaluation

Keep existing OBSERVABILITY_ENABLED and EVALUATION_ENABLED, regional URL and keys. Root includes provider call purposes, rewrite/recovery, structured route and guardrail aggregate timing; executed stages have spans. Existing background evaluation uses bounded queue and exports queue delay; no request-level flush. Offline summary trace distinguishes execution and quality failures and false abstention. Source matching still requires exact filename and locator; evidence whitespace normalized (note metric version change for comparisons). No frontend analytics.

    uv run python -m scripts.run_evaluation --suite sample
    uv run python -m scripts.run_evaluation --suite complex --include-probes --run-name phase4-complex
    uv run python -m scripts.run_evaluation --suite phase4 --run-name phase4-visual-structured
    uv run python -m scripts.benchmark_phase4 --profile phase3-like --suite complex --limit 10 --repeat 2 --workers 1 --judge
    uv run python -m scripts.benchmark_phase4 --profile phase4 --suite complex --limit 10 --repeat 2 --workers 1 --judge
    uv run python -m scripts.benchmark_phase4 --profile phase4 --suite phase4 --limit 8 --repeat 2 --workers 4 --judge

Inspect Langfuse Tracing / Scores / Datasets / Experiments. Benchmark summary traces report P50/P95/P99, error rate, completion count, peak RSS, cumulative CPU and quality averages. First iteration clears embedding cache; not necessarily cold OS/model. Judge calls are outside measured request latency; throughput includes evaluation. Compare actual Phase 3 run on same corpus/config/hardware/model; phase3-like profile is approximation, not untouched Phase 3. Profiles isolate rewrite, parallel, cache and structured routing. Real speedup/cost/security error rates, remote vision and live Langfuse experiments not measured here (no user API keys or live DB). No 30% P95 claim. phase4_security.jsonl is review fixtures, not certification.

## Rollback

Stop backend; disable CONDITIONAL_REWRITE, PARALLEL_HYBRID, STRUCTURED_ENABLED, VISION_ENABLED, GUARDRAILS_REUSE_CHECKS, SKIP_UNCHANGED_DERIVED, REWRITE_RECOVERY, ADAPTIVE_TOP_K; set EMBEDDING_CACHE_SIZE=0. Keep mandatory guardrails enabled. For exact rollback restore Phase 3 source, pre-migration catalog and Qdrant backup. DuckDB is an additional file Phase 3 ignores. Selective vision reindex changes affected vectors, so restore their backup if rolling them back. Never delete the Qdrant volume.
