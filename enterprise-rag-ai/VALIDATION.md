# Validation report

Tested on Linux, Python 3.11.18 (uv-managed), Node.js 24.24.0, npm 11.21.3.
Backend lock resolved with qdrant-client 1.13.3, matching Compose server minor version v1.13.x.

## Verified

- Python 3.11 dependency sync with uv.lock: PASS.
- Python compilation and core imports / API schema: PASS.
- pytest: **19 passed**. One expected warning: local Qdrant payload indexes have no effect in embedded mode; server indexes remain implemented.
- Real PDF text and native table, image-only PDF OCR, PNG/JPG/JPEG OCR, DOCX table, CSV, Excel, JSON, TXT, Markdown sample extraction: PASS.
- Unique chunk IDs, actual PDF page numbers, no fictional pages for other formats, row-label preservation, token limit, duplicate signature detection, RRF and rank separation, validated filter schema, budget selection and citation ID checks: PASS.
- Query rewriting and generation JSON contract using mocked API responses, invalid-citation abstention: PASS.
- Real in-memory Qdrant API integration with deterministic mocked dense/sparse embeddings and mocked generation: multi-format upload with failed file isolation, duplicate detection, filtered dense/sparse/hybrid retrieval, manual/explicit conflict rejection, configuration persistence, metadata values, reindex, delete, no-evidence abstention: PASS.
- Real FastEmbed BM25 model asset download and document/query vector generation: PASS.
- Additional disk-backed embedded Qdrant smoke with real BM25 vectors, named dense vectors, IDF modifier, metadata filtering, close/reopen: PASS. Run from backend: uv run python -m tests.integration.smoke_bm25.
- npm package-lock install, TypeScript typecheck and Vite production build: PASS (33 modules transformed).

## Not verified

- Live OpenAI embedding, rewriting, chat generation, real judge scores or dollar estimates (no user's API key used).
- Docker Compose server startup, remote Qdrant payload indexes and named Docker volume persistence (Docker executable not available in test environment). Local Qdrant verifies the data/query interface and local reopening only.
- Optional CrossEncoder weight download/inference (extra dependencies intentionally not installed).
- Browser end-to-end interaction against a live fully indexed backend; frontend build/typecheck verified.
- Large files, concurrency/load, diverse scanned PDF layouts, production hardening and measured quality on the golden dataset. The evaluation script is provided; no evaluation scores are invented.

## Requirements coverage

| Requirement | Implemented in |
|---|---|
| FR-01 | API documents, SQLite service, upload validation, SHA-256, independent statuses, UI |
| FR-02/03 | ingestion/parsers, sample files and real parser tests |
| FR-04/05/06 | table_chunker, chunker, metadata_extractor, schemas, source cards |
| FR-07/08 | embeddings/dense and sparse, Qdrant collection/repository, Docker Compose |
| FR-09/10 | query_rewriter, explicit/manual/inferred metadata_filter, API schema |
| FR-11/12 | branch search, RRF, optional CrossEncoder |
| FR-13/14 | generation, context budget, validation, separate evidence lists |
| Frontend | Chat, Documents, Settings in React/TS, CSS, Vite |
| Evaluation | golden.json + evaluation/run.py |
| Persistence | catalog, uploads, settings JSON and Qdrant Docker volume |

See README.md for setup, design decisions, instructions and prototype limitations.
