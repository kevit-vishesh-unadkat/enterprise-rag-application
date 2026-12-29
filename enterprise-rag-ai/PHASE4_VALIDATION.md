# Phase 4 validation — actual local results

## Reproducible baseline

Input archive: enterprise-rag-ai-phase-3-revised.zip
SHA-256: bcc6f1303eb4d053c426fc2dcc5ea0faf947427e7af5cb93e8e4045f3db690a0

Python 3.11.18; uv locked install; baseline original test suite: 31 passed, 1 skipped. No OpenAI or Langfuse credentials or user's Docker Qdrant were used. Existing corpus fixtures and golden suites remain unchanged; the new phase4 suite has 8 records. Actual Phase 3 live latency baseline is not available; no production P95 measurement or before/after claim.

## Final checks

- Python compileall on app/scripts/tests: passed.
- uv lock --check: passed; DuckDB 1.4.3 pinned.
- Backend pytest: 44 passed, 1 skipped (official Presidio spaCy model not installed); six existing Typer deprecation warnings. Includes original tests and 13 new tests.
- Frontend npm ci and npm run build: passed (TypeScript noEmit and Vite). All 15 frontend files and all 5 original app/schemas files byte-identical to Phase 3 ZIP.
- CLI help for offline evaluation and benchmark: passed; suites load 10 sample, 41 complex default/45 including probes, 8 Phase 4.
- Actual bundled CSV data, DuckDB: Paid sum INR 42,350; confirmed full-time HR / RJK count 8. Typed DuckDB exact queries, parameter-injection rejection, read-only file access rejection, nested JSON preservation, Excel sheet selection and API upload/reindex/delete tested locally. API uses local in-memory Qdrant and mocked provider calls. No claims of live API accuracy.
- Mocked vision response schema, unreadable/approximate checks, privacy gating before transmission, cache hits and revalidation tested. No live vision provider call.
- Reference normalization tested: original filename and page must still match; whitespace normalization avoids incidental line-break mismatch.
- Baseline Guardrails AI regression tests passed except skipped local Presidio model test. Added per-trace validation reuse test; no claim of equivalence for new classifiers.

## Acceptance status / known incomplete scope

Implemented and locally validated: typed DuckDB tables, safe parameterized plan compiler, deterministic full-table queries and mixed retrieval for selected IDs, lifecycle gating and backfill, conditional rewrite and single recovery path, bounded parallel hybrid with original branch scores, bounded query embedding cache, optional vision path, source filename hash repair, audit, offline score extensions and benchmark harness.

Not completed or not verified: the full 15 independent guardrail matrix, new local security/relevance/entailment classifiers and calibrated escalation, parallel guardrail execution, broad adaptive multi-hop/decomposition (not present in revised baseline), general natural-language structured planning accuracy, exhaustive JSON nested-path/array queries/joins, reliable exact chart ingestion into DuckDB, DOCX embedded figures, persistent vision cache, end-to-end request deadline, multi-process DuckDB lifecycle, complete requested Langfuse metric inventory, labeled adversarial false-positive/negative thresholds, full load/security regression with live provider, and 30% warm P95 goal. Existing optional stages remain conditional. Safe baseline validators remain rather than weakening behavior or installing unverified models. Fully production-ready acceptance is therefore not established.

## Repeat
From backend:
    uv sync --locked
    uv run python -m compileall -q app scripts tests
    uv run pytest -q
From frontend:
    npm ci
    npm run build

See PHASE4_README.md for safe migration, live experiments and rollback.
