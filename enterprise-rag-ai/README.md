# Phase 4 upgrade

See [PHASE4_README.md](PHASE4_README.md) for migration, new settings, evaluation, benchmark and limitations. [Phase 4 requirements](PHASE4_REQUIREMENTS.txt) · [Validation](PHASE4_VALIDATION.md).

# Phase 3 revised — start here

Follow [PHASE3_REVISED_README.md](PHASE3_REVISED_README.md) for the current installation and migration instructions. The original Phase 1 guide follows for reference.

# EnterpriseRAG AI — Phase 2

**Upgrade and Langfuse setup:** [PHASE2_README.md](PHASE2_README.md) · [Phase 2 requirements](PHASE2_REQUIREMENTS.txt) · [Validation](PHASE2_VALIDATION.md)

## Original Phase 1 documentation

A local, enterprise-oriented **RAG-first prototype** based on REQUIREMENTS.txt. It includes the work described by roadmap phases 1–7, not only environment setup. No agents, LangChain or LangGraph are required. All sample data is synthetic.

## Quick start (Ubuntu)

Prerequisites: Python 3.11 via uv, Node.js 20+ with npm, Docker Engine with the Compose plugin, Tesseract OCR, internet for dependency/model downloads, and an OpenAI API key with embedding and chat model access.

From the extracted project directory:

```bash
sudo apt update
sudo apt install -y tesseract-ocr tesseract-ocr-eng
# If uv is not already installed, install it from https://docs.astral.sh/uv/getting-started/installation/
uv python install 3.11
docker compose up -d qdrant
```

Terminal 1 — backend:

```bash
cd backend
cp .env.example .env
# Open .env and set OPENAI_API_KEY to your own key.
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2 — frontend, from the project root:

```bash
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**. API Swagger UI: http://127.0.0.1:8000/docs. Health: http://127.0.0.1:8000/api/health. The Vite dev proxy forwards /api to the backend. For a compiled frontend, run npm run build, then npm run preview (the Vite preview proxy also forwards /api locally; production deployment needs a proper reverse proxy).

### First use

1. Open **Documents**, select multiple files from backend/data/samples (excluding generate_samples.py), optionally supply a shared metadata override, then upload. The sample files contain their own reliable explicit metadata where applicable; leave shared overrides empty for the golden dataset.
2. The first embedding requests may download BM25 tokenizer/stopword assets and the tiktoken encoding. Wait for the uploads to finish. Individual failures and duplicates appear separately.
3. Open **Chat** and ask “How many annual leave days does the HR team receive? department=HR version=2026”.
4. Expand cited sources, context supplied to the model, and retrieved candidates. PDF pages are 1-based physical pages, not printed page labels. Unpaginated sources have no page number.
5. Try “What is Rahul's annual leave?” for CSV; “What is the Helpdesk extension?” for a PDF table; “When does a visitor badge expire?” for scanned PDF OCR.
6. Use **Settings** to compare dense, sparse, hybrid and optional reranking. Settings are persisted across backend restarts.

To enable optional reranking:

```bash
cd backend
uv sync --locked --extra rerank
```

Then enable the switch in Settings. The CrossEncoder model downloads when first called. It uses CPU by default or the device chosen automatically by sentence-transformers. Install may require substantial disk space; cold latency can be high. If reranking fails, retrieval continues with a visible warning.

## Architecture

```text
Uploads → validation → SHA-256 duplicate check → parser/OCR
       → explicit metadata + user overrides → labeled rows / token chunks
       → batched OpenAI dense + FastEmbed BM25 vectors
       → Qdrant named dense/sparse vectors + metadata + indexes

Question + history → optional rewrite + explicit/inferred/manual filters
       → database-filtered dense and/or sparse searches
       → reciprocal rank fusion → optional CrossEncoder
       → deduplicated token-budgeted context
       → OpenAI grounded answer JSON → validate cited IDs → React evidence UI
```

The SQLite catalog stores document status and metadata, raw source files live under backend/data/uploads, and Qdrant vectors persist in the Docker named volume. Use one backend process for this prototype. Stop/start Compose without deleting volumes to retain data. Do not run docker compose down -v unless you intentionally want to erase Qdrant's data. Back up both the Qdrant volume and backend/data together; if storage is lost, reindex documents from the stored source files.

### Retrieval settings and models

Default: OpenAI gpt-4.1-mini, text-embedding-3-small (1536 dimensions), Qdrant/bm25, 512-token chunks, 64-token overlap, 20 retrieval candidates per branch, fused Top-K 20, 5 context chunks, context budget 4500 tokens, optional reranking disabled. Settings are configurable via backend/.env and the /api/config endpoint. Split/embedding settings require reindexing to affect existing documents. Use a fresh collection when changing embedding dimensions/model or BM25 representation and reindex the corpus.

- Dense uses cosine similarity; sparse uses BM25 term weights and Qdrant IDF modifier.
- Hybrid uses RRF: sum of 1 / (60 + branch rank). Fused score is not a probability or raw cosine similarity.
- Automatic rewriting resolves conversational references from up to 20 prior messages; filters are inferred from explicit mentions. A rewrite failure uses the original query and reports a warning.
- Manual filters and explicit field=value filters remain applied even when automatic metadata extraction is disabled. Values are exact/case-sensitive; use available metadata choices. Manual selection overrides inferred values; contradictory explicit/manual values are rejected. No-match filters are not removed.
- Reranking preserves dense/sparse, fused and reranking ranks and scores separately. Context selection skips repeated text and stays within the serialized evidence-token budget; system prompt, history and completion tokens are additional.
- Metadata and evidence travel from the parser to Qdrant and all three frontend evidence lists.
- The generator abstains on no evidence, invalid citation IDs or missing required citation support. ID validation is not factual verification; the optional evaluator scores faithfulness.
- Actual token usage is tracked for successful rewriting, query embedding and generation calls. If you set the three price variables in .env, cost estimates use your configured USD per million token rates. They exclude ingestion, judge and failed/unreported API calls and local computation. Otherwise cost is unavailable instead of fabricated.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Dependency status |
| POST | /api/documents/upload | Multipart files + optional metadata JSON |
| GET | /api/documents | List catalog |
| GET | /api/documents/{id} | Detail |
| GET | /api/documents/{id}/chunks | Indexed payloads |
| DELETE | /api/documents/{id} | Delete source, catalog and associated vectors |
| POST | /api/documents/{id}/reindex | Reparse/re-embed saved source |
| POST | /api/documents/{id}/retry | Alias for reindex |
| POST | /api/retrieval/search | Retrieval and context diagnostics, no answer generation |
| POST | /api/chat/query | Full RAG answer |
| GET | /api/metadata/filters | Filterable values from ready document payloads |
| GET | /api/config | Settings |
| PATCH | /api/config | Validate and persist a partial config update |

Examples, from project root:

```bash
curl -F 'files=@backend/data/samples/hr_policy.md' \
     -F 'files=@backend/data/samples/directory.csv' \
     http://127.0.0.1:8000/api/documents/upload

curl -H 'Content-Type: application/json' \
  -d '{"question":"How many days of leave are allowed?","filters":{"department":"HR","version":"2026"}}' \
  http://127.0.0.1:8000/api/chat/query

curl -H 'Content-Type: application/json' \
  -d '{"question":"HR leave","config":{"mode":"hybrid","top_k":20,"final_top_n":5,"rewrite":false,"metadata_filtering":false}}' \
  http://127.0.0.1:8000/api/retrieval/search
```

Upload metadata keys: department, category, version, section. A supplied value overrides extracted document-level metadata; actual section headings take precedence where available. The upload response contains a per-file status, document ID or error. The synchronized ingest request is independent per file; the UI polls the catalog while working. Retry/reindex uses the retained original file. Equal bytes are considered duplicates even with a different filename or metadata; delete/reupload if a new metadata version of identical bytes is essential.

## Evaluation

Start backend and Qdrant first. From backend:

```bash
uv run python -m evaluation.run --ingest
# Optional LLM-as-judge metrics (additional billed calls):
uv run python -m evaluation.run --judge
# Optional reranking comparison, after installing rerank extra:
uv run python -m evaluation.run --judge --rerank
```

The golden dataset contains 10 questions spanning single-hop, ambiguity, metadata, spreadsheet/CSV/Word/PDF tables, image OCR, scanned OCR and unanswerable questions. Each includes expected answer and reference source selectors (filename + evidence substring, portable across reingestions). The runner compares dense, sparse and hybrid using identical questions and settings. It reports per-question and aggregate Recall@K, MRR, context precision/recall using source selector relevance, stage latency, tokens and configured cost. Unanswerable retrieval metrics are null, not misleading zeroes. The judge measures faithfulness, answer relevancy and answer correctness using answer, context and expected answer; absent judge metrics are null. These are lightweight proxy metrics, not RAGAS claim-level metrics or human ground truth. OCR has multiple equivalent source files; its recall measures coverage of those reference selectors. Running the evaluation makes actual OpenAI calls; judge costs are separate from pipeline usage. Results are saved to backend/evaluation/results.json.

## Tests

```bash
cd backend
uv sync --locked
uv run pytest -q
uv run python -m compileall -q app tests evaluation
cd ../frontend
npm ci
npm run build
```

The integration suite uses actual Qdrant local mode with deterministic mock embeddings and mock generation, not Docker or billed calls. Parser tests use real generated fixtures and Tesseract, and the first tokenization call needs encoding assets. See VALIDATION.md for exact verification results.

## Scope notes and limitations

- This is not a production-security boundary: no authentication, authorization, tenant isolation, job queue, distributed locks, malware scanning, or high-availability storage. Bind services to localhost; do not expose publicly or upload confidential files unless you have permission to send their text to the configured OpenAI service.
- File signatures, size limits, office archive size, image pixels and PDF page count are checked; this is not a complete upstream body-size limit or file sandbox. Use trusted local documents. One process avoids catalog race conditions.
- OCR uses Tesseract for standalone images and image-only/near-empty PDF pages; mixed raster/text pages and scanned tables do not have guaranteed full layout reconstruction. It does not interpret charts or visual semantics.
- Native PDF tables use PyMuPDF geometry detection; Word, Excel and CSV use native row structures. The first row is assumed to be headers. Complex multi-level/merged headers, formulas without cached values, and arbitrary visual layouts may require custom processing. CSV uses Python's csv reader and XLSX uses openpyxl (rather than dataframe conversion to retain original row numbers); Pandas is installed for extensions.
- Each structured record is an atomic labeled chunk; if a record exceeds CHUNK_SIZE, ingestion fails with a clear error instead of splitting or losing column associations. Text uses token-budgeted chunks with paragraph/sentence/word boundary preference.
- Reliable metadata is explicit labeled text or user-provided; headings are heuristics for PDFs, and DOCX/TXT/MD have no invented pagination. Metadata filters are retrieval constraints, not authorization.
- Full visual understanding, streaming, adaptive/multi-hop RAG, observability, RBAC, multi-tenancy, and advanced guardrails are deliberately outside initial scope. Optional CrossEncoder support is included, but requiring model downloads and extra dependencies.
- Live OpenAI responses, real server Qdrant/Docker persistence, and browser end-to-end behavior still need local validation with your API key and Docker. The generated project contains no API credentials.
