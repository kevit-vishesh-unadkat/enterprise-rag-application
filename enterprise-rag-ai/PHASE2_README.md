# Phase 2 — backend observability and RAG evaluation

This is the full Phase 1 application with backend-only Langfuse instrumentation, evaluation, datasets and experiments. The frontend, API schemas, Qdrant collection schema, catalog and document IDs are unchanged. No reindex is required to enable Phase 2. The original README remains the Phase 1 installation guide.

## Upgrade your already-running Ubuntu project

1. Stop the backend and frontend. Back up your existing project, especially backend/.env, backend/data (catalog, settings and uploads), and the Qdrant volume. Do not delete Docker volumes.
2. Extract this archive into a separate staging directory, then copy the new project source over your existing project. Preserve your existing backend/.env and backend/data contents. The new backend/data/evaluation directory contains only synthetic fixtures. If you instead run from a new directory, copy your original data and .env and use the same Compose project/volume name (inspect with docker compose ls). Do not run two backends against the same catalog.
3. From the existing root: docker compose up -d qdrant. If Docker Desktop context was selected but Engine is running, use docker context use default. Resolve Docker socket access through your system administrator.
4. From backend: uv sync --locked (or uv sync --locked --extra rerank if using CrossEncoder).
5. Create a Langfuse project at https://cloud.langfuse.com (or your approved self-hosted instance). Create project API keys. Set the matching regional base URL and copy the following settings into your existing backend/.env. Never paste keys into frontend code or Git.

```dotenv
OBSERVABILITY_ENABLED=true
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
APP_ENVIRONMENT=development
APP_VERSION=phase-2.0
PROMPT_VERSION=phase1-v1
TRACE_CONTENT_ENABLED=false
EVALUATION_ENABLED=true
EVALUATION_SAMPLE_RATE=1.0
EVALUATOR_MODEL=gpt-4.1-mini
EVALUATION_TIMEOUT=45
EVALUATION_WORKERS=2
EVALUATION_QUEUE_SIZE=16
```

Start backend:
```bash
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Start frontend from frontend: npm ci && npm run dev; open localhost:5173. Ask a question or upload a document. Nothing new is rendered in React. Set EVALUATION_SAMPLE_RATE=0.1 or lower for production and EVALUATION_ENABLED=false to disable extra judge calls. Telemetry alone needs no additional OpenAI requests. Graceful shutdown drains active evaluations and flushes buffered telemetry; an abrupt shutdown can lose queued work.

Privacy: TRACE_CONTENT_ENABLED defaults to false. Input/output text and human source labels are withheld; IDs, numerical scores and structural metadata remain visible. Set true ONLY for approved synthetic data or an approved environment. Basic secret/email/phone redaction is not a complete PII detector. The online judge sends question, actual context, answer and citations to OpenAI even if Langfuse content logging is off; enable online evaluation only with your data processing authorization. Offline publishing sends synthetic golden reference records to Langfuse. Restrict dashboard access. The optional X-Session-ID header is hashed and used for session grouping; the unchanged frontend does not send it. Prompt version is a custom label matching the code prompt; managed Langfuse Prompt Registry is not introduced.

## Dashboard

Use the Langfuse project's tracing/observations view; filter by trace name, environment or tags:
- enterprise-rag-query: query analysis, actual rewrite generation and applied metadata extraction, dense/sparse embeddings, Qdrant branches, RRF, optional reranking, context construction, actual answer generation, citation validation, response construction.
- enterprise-rag-retrieval: same retrieval-only stages.
- enterprise-rag-ingestion: per-file validation, duplicates, parsing, OCR, table/row extraction, metadata, chunking, embeddings and Qdrant upsert. Partial file failures are separately marked.
- enterprise-rag-evaluation: separate reference-free or reference-based evaluator spans and judge-generation usage; source_trace_id links to the original trace. Scores are submitted on the original trace ID, not on the evaluator trace. Dataset experiments also attach scores to the native dataset item trace.

Open a trace to inspect nested latency, model, tokens, USD cost, raw-vs-final citations where applicable, separate branch and reranker scores, context size and config. RRF is the retrieval_score in hybrid mode, not a cosine similarity. Root wall_ms is elapsed time, not the sum of overlapping spans. Stage durations are captured in stage_ms arrays. Context tokens are content-only tokenizer estimates. Provider usage is actual response usage; missing usage/prices are null. Configure USD per million provider rates using backend/.env.example; if absent Langfuse can calculate native model prices where supported. Failed or unreported provider usage and local compute are not magically billed estimates. Evaluator cost is separate. Retry counts are observed HTTP attempts minus one, timeout counts are terminal failures at tracked provider/OCR stages; no streaming TTFT is available because baseline generation is nonstreaming.

Use dashboard/custom charts or export for p50/p95 of request_latency_ms or observation duration, mean request_success/error, zero_result/abstained rates, cost/token totals and model/strategy groupings. File-weighted ingestion success = sum(ingestion_ready_files)/(sum(ingestion_ready_files)+sum(ingestion_failed_files)); duplicate files are excluded. Do not average per-batch percentages as if batches were equal. Native Langfuse charts/layout and model pricing vary by deployment/version. The SDK integration is verified locally, not a signed-in dashboard. Scores with missing prerequisites are not sent as numeric zeros; names of unavailable metrics are stored in evaluator observation metadata. Metrics from different top-K/strategies need matching dataset and config groupings. Run metadata includes sample count.

## Evaluation metrics

| Metric | Interpretation |
|---|---|
| Precision@K | Unique evidence-hit chunks divided by K, including missing slots |
| Recall@K / Hit Rate / MRR | Covered reference selectors / total; any hit; reciprocal rank of first hit |
| NDCG@K | Discounted graded gains vs ideal selector order |
| Context precision/recall | Rank-aware precision at relevant positions and evidence selector coverage in supplied context |
| Context relevance | Judge semantic relevance of supplied evidence |
| Faithfulness / hallucination rate | Supported / unsupported factual claims divided by all factual claims |
| Answer relevancy / correctness / completeness | Judge addresses original intent, matches verified reference, covers components |
| Numerical accuracy | Exact numeric/unit check when single verified value exists; otherwise judge |
| Citation validity | Raw generated citation IDs present in actual supplied context |
| Citation correctness / completeness | Correctly supporting citations / citations; supported citation-requiring claims / such claims |
| Source metadata accuracy | Reference-matched cited evidence matches independently labeled source locations |
| Rewrite accuracy | Judge whether rewritten query preserves entities, intent and history |
| Metadata filter accuracy / compliance | Exact expected conditions match; proportion of returned chunks satisfying applied filters |
| Reranking delta | MRR, NDCG and precision difference over same candidates before/after |
| Ambiguity / version / table / OCR | Category-specific judge scores against labeled reference |
| Multi-hop evidence coverage | Required distinct sources recovered; multi-hop answer accuracy via reference correctness |
| No-answer accuracy | Abstains when unanswerable and does not abstain when answerable |
| Adaptive routing | Unavailable: Phase 1 uses static strategy only |

Rank metrics use closed-world reference selectors (filename + text fragment + known source locator) rather than claiming exhaustive relevance judgments for every possible future chunk. A selector is credited once; unlabeled evidence receives no ranking credit, not a claim that it is truly irrelevant. Scores are reproducible without hard-coding unstable document/chunk IDs. LLM judge is a rubric-based approximation, not human ground truth. No-claim answers and empty citation lists have undefined claim ratios. Reference-dependent metrics are unavailable online, and skipped/inapplicable stages are not failures. Source metadata accuracy only checks verified field labels where present; source names and page numbers are preserved, not synthesized.

## Golden datasets and offline experiments

Sample: 10 original golden records in backend/data/evaluation/golden_dataset.jsonl. Complex: 45 records from the earlier synthetic benchmark, including conflicting versions, OCR, ambiguous entities, calculations, multi-source reasoning and no-answer cases. The original complex input files and upload manifest are bundled under backend/data/evaluation. Upload the sample or complex documents before running its corresponding suite. For complex uploads, use each file's exact metadata from complex_upload_manifest.csv (leave blank fields blank). Do not upload the manifest or benchmark JSONL files as evidence. No auto ingestion or deletion is performed by the evaluation script. The default complex suite contains 41 core questions; add --include-probes for four vision-only/full-table aggregation probes (not supported natively by the baseline). Prior reference answers/locator labels are reused from the original benchmark, not independently re-adjudicated by a human in this release.

From backend, with real keys configured:
```bash
uv run python -m scripts.run_evaluation --suite sample --limit 2
uv run python -m scripts.run_evaluation --suite complex --run-name complex-baseline
uv run python -m scripts.run_evaluation --suite complex --no-judge --run-name deterministic
uv run python -m scripts.run_experiments --suite complex --group strategy --run-name retrieval-v1
uv run python -m scripts.run_experiments --suite complex --group top-k --run-name k-v1
uv run python -m scripts.run_experiments --suite complex --group rerank --run-name rerank-v1
uv run python -m scripts.run_experiments --suite complex --group rewrite
uv run python -m scripts.run_experiments --suite complex --group filter
uv run python -m scripts.run_experiments --suite complex --group context
uv run python -m scripts.run_experiments --suite complex --group model --models gpt-4.1-mini gpt-4.1
```
Use unique run names and --limit for quick checks. Find the versioned dataset under Langfuse Datasets, then select experiments/runs and compare metrics; native dataset item links associate traces. Filter labels are not given as inputs to the automatic filter extraction tests; strict user-explicit field=value filters remain respected even when inference is disabled. --no-judge still generates answers, so it is not a free run. --group all can multiply API costs; check limits first. Generation model changes apply only in the CLI process. Cold-start reranker/download overhead affects the first run; warm up and repeat when comparing.

Chunk size comparison: create separate empty collections and separate DATA_DIRs per size, e.g. COLLECTION=enterprise_eval_256 and DATA_DIR=/tmp/enterprise-eval-256, CHUNK_SIZE=256; repeat for 512/1024. Start a separate backend with each environment, ingest the same synthetic corpus, run CLI with matching collection and data-dir variables, compare runs. Never change the production collection/index and do not reindex production documents for experiments. The CLI deliberately does not create or alter indexes. Adaptive routing and iterative multi-hop retrieval experiments are not implemented because neither feature exists in Phase 1; multi-hop benchmark scores measure evidence coverage of the actual static retriever.

## Verification

See PHASE2_VALIDATION.md for actual tests. No live Langfuse/OpenAI calls were made with personal credentials, so live dashboard ingestion, native experiment rendering and real quality/cost numbers require your smoke run. The optional CrossEncoder runtime requires model download; it is not proven against the complex corpus here. Online evaluation is best-effort, in-process and bounded, not a durable queue or guaranteed delivery mechanism.
