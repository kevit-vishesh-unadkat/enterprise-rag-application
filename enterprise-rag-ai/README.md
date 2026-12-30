# EnterpriseRAG AI — Phase 4

An enterprise-oriented, evidence-grounded Retrieval-Augmented Generation application built with FastAPI, React TypeScript, OpenAI and Qdrant. Phase 4 extends the revised Phase 3 implementation with selective vision understanding, exact structured retrieval using DuckDB, and query-time performance optimizations. It retains document management, source citations, built-in Guardrails AI validators and backend-only Langfuse observability and RAG evaluation.

> **Status:** Runnable local prototype; not a production security boundary. Phase 4 improved visual and structured answer capability. Actual latency improvements must be measured on the deployment environment.

## Contents

- [Development phases](#development-phases)
- [Phase 4 additions](#phase-4-additions)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [API reference](#api-reference)
- [Observability and evaluation](#observability-and-evaluation)
- [Testing and validation](#testing-and-validation)
- [Project structure](#project-structure)
- [Troubleshooting](#troubleshooting)
- [Limitations and next steps](#limitations-and-next-steps)

## Development phases

| Phase | Implemented capabilities |
| --- | --- |
| 1 — Core RAG | Multi-format parsing, Tesseract OCR, text/table chunking, dense/sparse embeddings, Qdrant, hybrid RRF, optional reranking, grounded answers and citations |
| 2 — Observability | Langfuse traces, latency, model usage, golden datasets, deterministic metrics and LLM-as-judge evaluation |
| 3 — Guardrails (revised) | Official Guardrails AI validators for injection, privacy, secrets, toxicity, output prompt leakage and optional provenance; no dedicated guardrail traces |
| 4 — Visual and structured RAG | Selective OCR + vision enrichment, typed DuckDB tables, structured and mixed retrieval, conditional rewriting, parallel hybrid search, caching and latency benchmarking |

## Phase 4 additions

| Feature | Implementation and benefit |
| --- | --- |
| Selective vision ingestion | Extract chart titles, legends, axes, values, units and relationships from authorized visual regions; retain original OCR/native evidence |
| Visual uncertainty | Store readable, approximate and unreadable values; downgrade uncorroborated numbers rather than inventing exact values |
| Vision cache | Reuse identical extractions based on image/OCR, model and policy settings; revalidate extracted text |
| DuckDB structured store | Index CSV, XLSX and top-level JSON records with typed columns and row provenance |
| Structured retrieval | Exact record lookup and full-dataset count, sum, average, minimum and maximum; optional grouping |
| Mixed evidence | Combine selected structured records with relevant policy chunks |
| Safe structured plans | Allowlisted operations, parameterized values, read-only execution and bounded resources |
| Conditional rewriting | Skip remote rewriting for eligible self-contained queries; combine rewrite and inferred metadata in one call when needed |
| Rewrite recovery | One fallback rewrite for eligible empty-context searches |
| Parallel hybrid search | Concurrent dense and sparse retrieval using identical filters and bounded workers |
| Query embedding cache | Bounded, process-local TTL/single-flight caching; no answer cache |
| Adaptive Top K | Optional limited default-candidate adjustment; explicit request settings remain respected |
| Validation reuse | Reuse identical successful checks within a request and skip redundant unchanged-derived checks |
| Source repair / audit | Repair known source filenames by exact file hash; audit golden reference availability |
| Benchmarking | Compare optimization profiles, cache state, request latency percentiles, errors and quality |
| Evaluation expansion | Additional visual/structured golden questions, false abstention and quality failure reporting |

## Architecture

### System overview

```mermaid
flowchart TD
    U[User] --> UI[React TypeScript Frontend]
    UI --> API[FastAPI REST API]
    API --> ING[Ingestion]
    API --> Q[Query Pipeline]
    API --> DM[Document Management]
    ING --> PARSE[Native Parsing and OCR]
    PARSE --> SAFE[Document Guardrails]
    SAFE --> V[Optional Vision Enrichment]
    V --> CH[Text and Table Chunking]
    CH --> EMB[Dense and Sparse Embeddings]
    EMB --> QD[(Qdrant)]
    ING --> DDB[(DuckDB)]
    DM --> CAT[(SQLite Catalog)]
    DM --> RAW[Original Files]
    Q --> IG[Input Guardrails]
    IG --> RW[Conditional Rewrite and Filters]
    RW --> ROUTE{Retrieval Router}
    ROUTE -->|Semantic or mixed| QD
    ROUTE -->|Structured or mixed| DDB
    QD --> RRF[RRF and Optional Reranking]
    RRF --> CTX[Context Builder]
    DDB --> CTX
    CTX --> CG[Context Guardrails]
    CG --> GEN[Grounded OpenAI Generation]
    GEN --> CIT[Citation Validation]
    CIT --> OG[Output Guardrails]
    OG --> UI
    API -.-> LF[Langfuse]
    OG -.-> EVAL[Background Evaluation]
    EVAL -.-> LF
```

### Stage 1 — Ingestion and indexing

```mermaid
flowchart TD
    A[Upload] --> B[Validate Type Size and Signature]
    B --> C[SHA-256 Duplicate Check]
    C --> D[Store Source File and Catalog Entry]
    D --> E[Format-specific Parser]
    E --> F[Native Text Tables and OCR]
    F --> G[Extract Document Metadata]
    G --> H[Document Guardrails]
    H --> I{Authorized Visual Candidate?}
    I -->|Yes| J[Vision Extraction and Validation]
    I -->|No| K[Native and OCR Blocks]
    J --> K
    K --> L[Chunk and Preserve Source Metadata]
    L --> M[Structured Indexing if Supported]
    M --> N[Batch Dense and Sparse Embeddings]
    N --> O[Qdrant Upsert]
    O --> P[Document Ready]
```

| Format | Processing |
| --- | --- |
| PDF | PyMuPDF native text, geometry-based tables, OCR on selected scanned pages, selective figures |
| DOCX | Paragraphs and tables using python-docx |
| CSV | Labeled row records |
| XLSX | Sheet-aware records using openpyxl |
| JSON | Record extraction; nested data is not a general relational query interface |
| TXT / MD | Native text |
| PNG / JPG / JPEG | Tesseract OCR and optional vision |

Text blocks use token-budgeted splitting with paragraph/sentence/word boundary preference. Table records remain atomic and carry column labels. Oversized rows fail explicitly rather than silently losing column associations. PDF citations use physical 1-based page numbers; unpaginated files do not receive invented page numbers.

### Stage 2 — Visual extraction

```mermaid
flowchart LR
    A[Image or PDF Region] --> B[OCR]
    B --> C[Privacy and Injection Checks]
    C --> D[Vision Cache or OpenAI Vision]
    D --> E[Validated Visual JSON]
    E --> F[Uncertainty Classification]
    F --> G[Extracted-text Safety Checks]
    G --> H[Text Evidence Blocks]
    H --> I[Vector Index]
```

Vision runs at ingestion/reindex time, not during every user question. The output captures type, title, axes, units, legends, labeled values, relationships, summary and uncertainty. OCR corroboration is a conservative heuristic, not full verification of label/number association. Visual measurements are not automatically promoted into exact DuckDB aggregates.

### Stage 3 — Query analysis, retrieval and generation

```mermaid
flowchart TD
    Q[Question and History] --> S[Input Guardrails]
    S --> A{Rewrite Needed?}
    A -->|Yes| RW[LLM Rewrite and Inferred Filters]
    A -->|No| OR[Original Query]
    RW --> F[Merge Explicit and Manual Filters]
    OR --> F
    F --> DS[Screen Changed Derived Query]
    DS --> R{Structured Route?}
    R -->|Semantic or mixed| DE[Dense Embedding Cache or API]
    R -->|Semantic or mixed| SP[Sparse BM25 Embedding]
    R -->|Structured or mixed| SQL[Validated DuckDB Plan]
    DE --> DQ[Qdrant Dense Search]
    SP --> SQ[Qdrant Sparse Search]
    DQ --> RRF[Reciprocal Rank Fusion]
    SQ --> RRF
    RRF --> MERGE[Merge Evidence and Deduplicate IDs]
    SQL --> MERGE
    MERGE --> P[Candidate Privacy Checks]
    P --> RK[Optional Semantic Reranking]
    RK --> CTX[Token-budgeted Context]
    CTX --> CI[Context Injection Check]
    CI --> G[Grounded Generation]
    G --> V[Citation Validation]
    V --> O[Output Validation]
    O --> RES[Final JSON Response]
    RES -.-> EVAL[Asynchronous RAG Evaluation]
```

Dense and sparse branches can execute concurrently; the wall-clock duration is approximately the slower branch plus scheduling and fusion overhead. RRF combines ranks, not raw cosine and BM25 scores:

```text
RRF(chunk) = sum(1 / (60 + rank_in_branch))
```

Structured-only routes bypass vector retrieval and reranking. Unsupported whole-dataset requests abstain instead of calculating from Top K. Mixed routing gives exact evidence priority and merges relevant vector matches. This is bounded routing, not unrestricted agentic decomposition.

### Stage 4 — Grounding, citations and evaluation

The generator receives the question, rewritten query, conversation history and selected evidence with source IDs. It returns an answer, citation IDs and an insufficient-evidence flag. Citation validation checks IDs against supplied context; output guardrails run before non-abstaining answers are released. Citation validity alone does not establish factual correctness.

The frontend distinguishes:

- **Retrieved candidates:** retrieval results and ranks/scores.
- **Context supplied to LLM:** evidence selected within the context budget.
- **Cited sources:** valid sources referenced by the answer.

Evaluation runs separately from the response path using a bounded background queue when enabled. Golden evaluation compares against expected answers and source selectors; LLM-as-judge complements deterministic metric calculation.

## Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | React 18, TypeScript, Vite, plain CSS |
| Backend | Python 3.11 target, uv, FastAPI, Pydantic |
| Generation / rewrite / vision | OpenAI, configurable model; packaged default gpt-4.1-mini |
| Dense embeddings | text-embedding-3-small, 1536 dimensions by default |
| Sparse embeddings | FastEmbed Qdrant/bm25, Qdrant IDF modifier |
| Vector DB | Qdrant Docker, image v1.13.6 |
| Analytical DB | DuckDB 1.4.3 |
| Document catalog | SQLite |
| OCR | Tesseract, Pillow, PyMuPDF |
| Reranking | Optional CrossEncoder ms-marco-MiniLM-L-6-v2 |
| Security | Official Guardrails AI validators, local Presidio/spaCy |
| Observability | Langfuse |
| Testing | pytest, TypeScript build checks |

### Storage

| Store | Location (defaults) | Contents |
| --- | --- | --- |
| Qdrant | Docker volume mounted at /qdrant/storage | Named dense/sparse vectors, payload metadata, chunk text |
| DuckDB | backend/data/structured.duckdb | Typed records, dataset and row provenance |
| SQLite | backend/data/catalog.sqlite3 | Document IDs, hashes, metadata, status and errors |
| File storage | backend/data/uploads/ | Original uploaded bytes under document IDs |
| Retrieval configuration | backend/data/config.json | Persisted retrieval preferences, when saved |
| Caches | Backend process memory | Bounded query embeddings and vision descriptions |

Do not edit database binary files manually. Inspect Qdrant using its dashboard or API: http://127.0.0.1:6333/dashboard.

## Installation

### Prerequisites

Ubuntu Linux, Python 3.11, uv, Node.js 20+, npm, Docker Engine with Compose, Tesseract English OCR, OpenAI API access and optional Langfuse credentials. Internet is needed for initial dependencies and model assets.

From the extracted project root:

```bash
sudo apt update
sudo apt install -y tesseract-ocr tesseract-ocr-eng
uv python install 3.11
docker context ls
docker compose ps
# Start only if the intended Qdrant instance is not already running:
docker compose up -d qdrant
```

### Backend

```bash
cd backend
cp -n .env.example .env
uv sync --locked
# Optional reranker: uv sync --locked --extra rerank
# Install the official PII validator's spaCy dependency after the final sync:
uv pip install --python .venv/bin/python https://github.com/explosion/spacy-models/releases/download/en_core_web_lg-3.8.0/en_core_web_lg-3.8.0-py3-none-any.whl
uv run --no-sync python -m nltk.downloader punkt punkt_tab
uv run --no-sync python -m scripts.check_guardrails
```

Edit backend/.env and add your own credentials. Never commit keys. Run a single backend process because the embedded DuckDB lifecycle is not designed for multiple concurrent writer processes.

```bash
uv run --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000
```

After another exact uv sync, reinstall the separately installed spaCy model if necessary.

### Frontend

From the project root in a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

| Service | Local address |
| --- | --- |
| React UI | http://localhost:5173 |
| API documentation | http://127.0.0.1:8000/docs |
| Health | http://127.0.0.1:8000/api/health |
| Qdrant dashboard | http://127.0.0.1:6333/dashboard |

### Upgrade from revised Phase 3

1. Stop the previous backend. Back up its .env, data directory (including catalog and uploads), and matching Qdrant volume/snapshots.
2. Extract Phase 4 into a new directory. Preserve the bundled golden datasets and carry over the old catalog/uploads and credentials. Reuse the intended Qdrant instance, collection and Compose volume.
3. Install dependencies as above. Merge new environment options, including APP_VERSION=phase-4.
4. With the backend stopped, review dry-run outputs before applying:
   
```bash
cd backend
uv run --no-sync python -m scripts.fix_source_names
uv run --no-sync python -m scripts.fix_source_names --apply
uv run --no-sync python -m scripts.backfill_structured
uv run --no-sync python -m scripts.backfill_structured --apply
uv run --no-sync python -m scripts.audit_evidence --suite complex
```

5. Start backend/frontend. Reindex affected images or PDFs if vision enrichment is authorized. Backfill existing structured records; it does not require re-embedding.

Never run docker compose down -v unless intentionally deleting persisted vector data. Metadata filters are not authorization controls.

## Configuration

The following is a testing-oriented example. Replace placeholder values and merge with backend/.env.example; do not overwrite existing credentials.

```dotenv
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSIONS=1536
QDRANT_URL=http://127.0.0.1:6333
COLLECTION=enterprise_rag
CHUNK_SIZE=512
CHUNK_OVERLAP=64
EMBEDDING_BATCH_SIZE=64
CONTEXT_TOKEN_BUDGET=4500

OBSERVABILITY_ENABLED=true
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_BASE_URL=https://cloud.langfuse.com
APP_ENVIRONMENT=development
APP_VERSION=phase-4
TRACE_CONTENT_ENABLED=false
EVALUATION_ENABLED=true
EVALUATION_SAMPLE_RATE=0.10
EVALUATOR_MODEL=gpt-4.1-mini
EVALUATION_WORKERS=2
EVALUATION_QUEUE_SIZE=16

GUARDRAILS_ENABLED=true
GUARDRAILS_PII_ENABLED=true
GUARDRAILS_INPUT_INJECTION=true
GUARDRAILS_TOXICITY_ENABLED=true
GUARDRAILS_DOCUMENT_INJECTION=true
GUARDRAILS_CONTEXT_INJECTION=true
GUARDRAILS_PROVENANCE_ENABLED=false
GUARDRAILS_MODEL=gpt-4.1-mini
GUARDRAILS_INJECTION_THRESHOLD=0.90
GUARDRAILS_TOXICITY_THRESHOLD=0.90

CONDITIONAL_REWRITE=true
REWRITE_MODEL=gpt-4.1-mini
REWRITE_RECOVERY=true
PARALLEL_HYBRID=true
EMBEDDING_CACHE_SIZE=256
EMBEDDING_CACHE_TTL=300
STRUCTURED_ENABLED=true
STRUCTURED_LLM_PLAN=false
ADAPTIVE_TOP_K=false
GUARDRAILS_REUSE_CHECKS=true
SKIP_UNCHANGED_DERIVED=true

VISION_ENABLED=false
VISION_EXTERNAL_APPROVED=false
VISION_MODEL=gpt-4.1-mini
VISION_MAX_REGIONS=8
VISION_CACHE_ENABLED=true
```

For approved synthetic visual data only, enable both VISION_ENABLED and VISION_EXTERNAL_APPROVED and reindex the affected files. External vision sends image pixels to the provider; OCR privacy screening cannot certify that pixels are free of sensitive information. Do not use it on unreviewed confidential images. Keep telemetry content disabled for confidential data.

Retrieval preferences are set in the UI or /api/config, not via arbitrary Top K environment variables:

| Setting | Default |
| --- | --- |
| mode | hybrid |
| top_k | 20 |
| final_top_n | 5 |
| rewrite | true |
| metadata_filtering | true |
| rerank | false |

ADAPTIVE_TOP_K applies to eligible requests with default K and no explicit request configuration. The frontend can supply its own config. Changing embedding models/dimensions requires a compatible new collection and corpus re-embedding.

## Usage

1. Open Documents and upload the source files from backend/data/samples or backend/data/evaluation/complex_sources. Do not upload golden JSONL as knowledge documents.
2. For complex data, preserve original filenames and use metadata from complex_upload_manifest.csv. Leave document-level department blank for mixed employee registries.
3. Wait until each document is ready. Duplicate bytes are identified by SHA-256.
4. Ask questions in Chat and compare cited sources with the context and retrieval candidates.
5. Adjust retrieval mode and reranking in Settings. Use explicit metadata filters when needed.

### Sample queries

- Simple: What is the standard HR shift timing?
- Policy ambiguity: Compare the annual leave rules for HR and non-HR employees in 2026.
- Mixed: What is AN-1002's annual leave entitlement based on the applicable policy?
- Exact lookup: Is CLM-5002 paid, and what is its approved amount?
- Structured: Across the full expense claims CSV, what is the total approved INR amount of paid claims?
- Visual: Ask for a comparison of labeled values in an uploaded chart.
- Abstention: Ask a question for which no supporting policy or records exist.

### Deterministic DuckDB query examples

```text
count rows in expense_claims_2026.csv
sum approved_inr in expense_claims_2026.csv where status = Paid
sum approved_inr in expense_claims_2026.csv group by status
```

For row fields that collide with document-level filters, use row_department or row_version where supported. For multi-sheet Excel documents use sheet_name. General arbitrary SQL, joins, and nested JSON analytical queries are not implemented. Keep STRUCTURED_LLM_PLAN=false for strict deterministic planning.

## API reference

All endpoints are under /api. Consult the running Swagger UI for exact request and response schemas.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | /api/health | Backend and Qdrant connectivity |
| POST | /api/documents/upload | Multipart document upload |
| GET | /api/documents | Document catalog |
| GET | /api/documents/{id} | Document details |
| GET | /api/documents/{id}/chunks | Indexed chunks |
| POST | /api/documents/{id}/reindex | Rebuild document index |
| POST | /api/documents/{id}/retry | Retry ingestion |
| DELETE | /api/documents/{id} | Delete document and related indexes |
| POST | /api/retrieval/search | Retrieval without generated answer |
| POST | /api/chat/query | End-to-end RAG query |
| GET | /api/config | Current retrieval configuration |
| PATCH | /api/config | Update retrieval configuration |
| GET | /api/metadata/filters | Available metadata values |

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/chat/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is the standard HR shift timing?","history":[]}'
```

### Security behavior

Official validators cover input injection (including common jailbreak attempts), secrets, supported PII entities, input toxicity, document/context injection and output prompt leakage. Optional provenance is off by default and requires its dependency extra. Candidate privacy checks precede reranking. Blocked requests return an explicit error; validator failures fail closed (503), and failed ingestion is reported per document. Request-local reuse applies only to identical successful checks, not cross-request security decisions.

No dedicated guardrails traces are exported. Root performance metadata can include aggregate validation counts and elapsed durations. These validators do not provide complete DLP, malware scanning, tenant isolation or security certification.

## Observability and evaluation

Set your regional Langfuse base URL and keys. Use Tracing to inspect enterprise-rag-query, enterprise-rag-ingestion, enterprise-rag-retrieval and enterprise-rag-evaluation. Explore Scores, Datasets and Experiments for quality metrics. No frontend analytics dashboard is added.

| Category | Metrics / trace fields |
| --- | --- |
| Performance | Total and stage latency, P50/P95/P99 benchmark, retry count, cache hits, token usage, known/configured cost |
| Routing | rewrite_executed, rewrite_recovery_success, structured_route, provider call purposes |
| Validation overhead | guardrail_wall_ms, guardrail_local_validation_ms, guardrail_remote_validation_ms, guardrail_checks, guardrail_duplicate_checks_saved |
| Retrieval | Precision@K, Recall@K, MRR, NDCG, context precision, context recall, hit rate |
| Generation | Faithfulness, hallucination rate, answer relevancy, correctness, completeness |
| Citations | Validity, correctness, completeness, source metadata accuracy |
| Other quality | Metadata and rewrite accuracy, numerical/table/OCR assessment, multi-hop evidence coverage, no-answer accuracy, false insufficient data |

Metrics depend on applicable golden references and evaluator availability. Context precision/recall use source selectors; wrong filenames can produce zero matches even if text is relevant. Missing references may produce null scores. Execution failures and poor-quality answers are different. Guardrail timing can overlap parent retrieval/generation measurements; do not add nested spans indiscriminately.

**Generation output logging:** The packaged Phase 4 generation and rewrite calls have capture_output=False intentionally. Validated output is available on parent pipeline/root observations subject to TRACE_CONTENT_ENABLED. Only for approved synthetic debugging, enable TRACE_CONTENT_ENABLED=true and set capture_output=True in app/generation/generator.py and app/retrieval/query_rewriter.py to see raw model output. Those raw outputs precede final validation and must not be exported for confidential data. Existing traces are not retroactively changed.

### Golden evaluation

From backend, after uploading matching source files and configuring Langfuse/OpenAI:

```bash
uv run --no-sync python -m scripts.run_evaluation --suite sample
uv run --no-sync python -m scripts.run_evaluation --suite complex --include-probes --run-name phase4-complex
uv run --no-sync python -m scripts.run_evaluation --suite phase4 --run-name phase4-visual-structured
```

| Suite | Items |
| --- | --- |
| sample | 10 |
| complex | 41 default, 45 including probes |
| phase4 | 8 |

These commands make live API calls. Use --limit for a small trial and --no-judge for deterministic-only evaluation. The separate phase4_security.jsonl contains review fixtures, not a security certification.

### Latency benchmarking

```bash
uv run --no-sync python -m scripts.benchmark_phase4 --profile phase3-like --suite complex --limit 10 --repeat 2 --workers 1 --judge
uv run --no-sync python -m scripts.benchmark_phase4 --profile phase4 --suite complex --limit 10 --repeat 2 --workers 1 --judge
```

Available profiles: phase4, phase3-like, rewrite-only, parallel-only, cache-only, structured-only. Test --workers 4 for concurrent load; --rerank to include the optional reranker. For meaningful before/after comparisons hold corpus, hardware, model, filters and evaluation settings constant. The phase3-like profile is an approximation, not an untouched Phase 3 build. Judge calls are outside measured request latency; benchmark throughput includes evaluation workloads. Check quality metrics alongside latency.

## Testing and validation

```bash
cd backend
uv run --no-sync python -m compileall -q app scripts tests
uv run --no-sync pytest -q
cd ../frontend
npm ci
npm run build
```

Recorded checks from the original Phase 4 delivery:

- Backend: 44 passed, 1 skipped because the official Presidio spaCy model was unavailable.
- Python compilation, locked dependency check and frontend TypeScript/Vite build passed.
- Local tests covered typed DuckDB operations, exact aggregates, parameter safety, Excel sheet selection, mocked visual extraction, cache/revalidation, reference normalization and document lifecycle.
- Example verified bundled structured results: paid claims sum INR 42,350; count of confirmed full-time HR employees at RJK = 8.
- Integration used local Qdrant mode and mocked provider calls. Live OpenAI, live Docker/Qdrant, live Langfuse and production latency/security acceptance were not independently verified.

See PHASE4_VALIDATION.md for the original verification report. These are historical delivery results, not a new test run of your locally edited copy.

## Project structure

```text
enterprise-rag-ai/
├── README.md
├── docker-compose.yml
├── REQUIREMENTS.txt
├── PHASE2_README.md
├── PHASE3_REVISED_README.md
├── PHASE4_README.md
├── PHASE4_REQUIREMENTS.txt
├── PHASE4_VALIDATION.md
├── backend/
│   ├── .env.example
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/             # Settings and TTL caches
│   │   ├── database/         # Qdrant and DuckDB
│   │   ├── embeddings/
│   │   ├── ingestion/        # Parsers, OCR, vision, chunking
│   │   ├── retrieval/        # Router, hybrid, structured and reranker
│   │   ├── generation/       # Context, grounded JSON, citations
│   │   ├── guardrails/
│   │   ├── observability/
│   │   ├── evaluation/
│   │   ├── schemas/
│   │   └── services/         # SQLite catalog and orchestration
│   ├── data/
│   │   ├── samples/
│   │   ├── evaluation/
│   │   └── uploads/
│   ├── scripts/              # Evaluation, benchmark, backfill and audit
│   └── tests/
└── frontend/
    ├── package.json
    └── src/
```

Runtime database files are created under backend/data, not shipped as prepopulated live databases.

## Troubleshooting

| Symptom | Suggested check |
| --- | --- |
| Docker daemon unavailable | Check docker context ls, systemctl status docker and docker info. Use the intended running Docker context. |
| Port 6333 already in use | Inspect docker ps; reuse the desired Qdrant instance instead of creating another. |
| Compose file not found | Run from the project root containing docker-compose.yml. |
| Safety validator unavailable (503) | Run scripts.check_guardrails; verify OpenAI key, dependency versions, spaCy model and NLTK assets. Do not disable mandatory safety checks to bypass failures. |
| Vision schema errors | Inspect the reported field; model output can contain nulls or uncertainty mismatches. The original archive uses a strict visual schema; apply validated normalization fixes if required. |
| No output in Langfuse generations | Check capture_output and TRACE_CONTENT_ENABLED; use raw capture only for authorized synthetic data. |
| Context precision/recall zero | Check corpus availability, original filenames, page/row selectors and evidence using the audit script. |
| Always insufficient evidence | Check ready document status, filters, retrieved candidates, context coverage and validation errors separately. |
| Slow requests | Inspect child spans and aggregate validation time; verify conditional rewrite/cache hits and reranker CPU overhead. |

## Limitations and next steps

- No authentication, tenant authorization, malware scanning, distributed ingestion, or high-availability deployment; keep services bound to localhost.
- Vision is selective ingestion-time enrichment, not comprehensive chart verification or query-time multimodal reasoning. DOCX embedded figures and comprehensive PDF visual region detection are not implemented.
- Structured querying is limited to supported typed operations, not unrestricted SQL, general joins or nested JSON path analysis. Cross-store writes are not atomic.
- Adaptive Top K is limited and opt-in. Full adaptive multi-hop decomposition is not implemented.
- Guardrails retain official synchronous validators; parallel validation, new local security classifiers and complete independent guardrail coverage are not implemented.
- Caches are bounded and process-local, not persistent semantic answer caches.
- No streaming endpoint or frontend token streaming is implemented in Phase 4.
- No measured production P95 reduction is claimed. Phase 4 visual quality improved in user testing, but observed latency remains a concern.
- Phase 5 proposal: profile retrieval/rewriting, optimize validator locking and concurrency, improve adaptive retrieval and conditional reranking, and introduce guardrail-aware status/response streaming. Preserve safety and golden quality while benchmarking.

For migration details, original acceptance status and earlier phase notes, refer to PHASE4_README.md, PHASE4_VALIDATION.md and PHASE3_REVISED_README.md in the project archive.
