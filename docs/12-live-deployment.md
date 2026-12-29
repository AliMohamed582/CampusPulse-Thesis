# Incremental live deployment and validation

Run commands from the repository root. Commands below use Docker Compose and work in
PowerShell as single lines. Use a staging database first. Never run `app.seed` in the live
database. Back up an existing database before applying migration 004; preserve its credentials
and volume. Changing POSTGRES_* does not change an already-initialized database password.

## 1. Environment and image

Copy `.env.live.example` to `.env` and fill POSTGRES_PASSWORD, distinct random API_KEY and
ADMIN_KEY (at least 32 characters), APIFY_API_TOKEN, and an explicit APIFY_MAX_RUN_USD.
Leave LIVE_COLLECTION=false initially. Do not retain the demo DATABASE_URL: when set it
overrides POSTGRES_*. Set POSTGRES_HOST=db inside Compose; for external managed PostgreSQL
use its host and require validated TLS (sslmode=verify-full with the server CA installed).
Local Python commands do not auto-load .env; Compose env_file does.

Select and record a full 40-character BAAI/bge-m3 commit SHA in MODEL_REVISION. Review the
model license and hardware budget. Allow several GB for weights/image/cache and benchmark
RAM with both API and indexer active (each process loads a model). CPU is supported; no GPU
service is required. Do not enable the optional reranker until its separate cache and pinned
revision have been deployed and evaluated.

```text
docker compose -f compose.yaml -f compose.live.yaml build
docker compose -f compose.yaml -f compose.live.yaml up -d db
docker compose -f compose.yaml -f compose.live.yaml run --rm migrate
docker compose -f compose.yaml -f compose.live.yaml --profile setup run --rm model-init
docker compose -f compose.yaml -f compose.live.yaml run --rm api python -m app.preflight --model
docker compose -f compose.yaml -f compose.live.yaml up -d api indexer
```

Model-init requires network access to Hugging Face; it stores the pinned model in model-cache.
Subsequent API/indexer startup requires cached files and refuses demo vectors. The Dockerfile
creates the model directory with the nonroot service user's ownership. For a preexisting volume
with other ownership, correct it explicitly before startup. Pin the tested image and resolved
dependencies after staging acceptance; the old requirements-tested.txt covers the demo runtime,
not the newly optional NLP/OpenAI packages.

## 2. Configure one authorized source and validate a bounded pilot

1. Confirm the real source URL and whether it is public without authentication. Complete the
   existing Phase 0 approval/access/privacy review. Keep unverified groups disabled.
2. In Apify Console, create a saved task for **one** source with a small result cap, explicit
   recent window, reviewed proxy settings and a fixed tested actor build number. Configure
   account spending limits too. Run a separately authorized bounded pilot. This can incur cost.
3. Export a small pilot dataset into a secure local staging path. Inspect timestamps/timezones,
   source identity, post IDs, URLs, missing text, media-only rows, count fields, comments and
   nested replies. Record input JSON, actor build, task ID, run ID, observed counts and coverage.
4. Edit config/sources.json for that source: canonical task_id, mapping and, only after boundary
   testing, date_input_keys={"start":"ACTUAL_KEY","end":"ACTUAL_KEY"},
   date_contract_verified=true. Comments need their own tested task, url_input_key, mapping and
   optional children contract. Remove the comments entry during a post-only pilot. Saved task
   input must contain the actual source URL and result limits; source registration alone does
   not rewrite remote task input. Do not copy page contracts blindly to group actors.
5. Validate the sample using the command below. It checks normalized rows only, not completeness,
   legal permission or saved-task/source identity. Then set contract_verified=true and enabled=true.

```text
docker compose -f compose.yaml -f compose.live.yaml run --rm -v "ABSOLUTE_SAMPLE_DIRECTORY:/samples:ro" api python -m app.validate_contract /samples/pilot.json --source giu_official
docker compose -f compose.yaml -f compose.live.yaml run --rm api python -m app.register_source --source giu_official --kind page --url "VERIFIED_FACEBOOK_URL" --approval-ref "EXISTING_APPROVAL_DOCUMENT_ID" --expires "FUTURE_ISO_TIMESTAMP_WITH_TIMEZONE"
```

Replace all uppercase placeholders; they intentionally do not claim a verified GIU identity.
Keep exported raw samples restricted and delete them under the research retention policy.
Set LIVE_COLLECTION=true and run the read-only authenticated preflight:

```text
docker compose -f compose.yaml -f compose.live.yaml run --rm api python -m app.preflight --model --apify
```

Use the existing bounded backfill command for a single recent window. Plan first; execute only
after checking source/task caps and approval. Replace dates with the tested window.

```text
docker compose -f compose.yaml -f compose.live.yaml run --rm api python -m app.backfill --source giu_official --start "2026-10-20T00:00:00+00:00" --end "2026-10-21T00:00:00+00:00"
docker compose -f compose.yaml -f compose.live.yaml run --rm api python -m app.backfill --source giu_official --start "2026-10-20T00:00:00+00:00" --end "2026-10-21T00:00:00+00:00" --max-windows 1 --execute
```

This populates PostgreSQL with pending records and provenance. Inspect ingestion_runs and
quality_events; do not equate SUCCEEDED with full coverage. Repeat the same bounded window
only if authorized: content IDs/counts should be stable and engagement snapshots may increase.
If POST outcome is uncertain, inspect Apify Console and use `app.resume LOCAL_RUN_UUID
--remote-id ACTUAL_REMOTE_ID` to finish the recorded run without a second paid dispatch.

## 3. Privacy review, indexing and answer validation

Use GET /admin/review with X-Admin-Key. Review identifiers and sensitive content before POST
/admin/content/CONTENT_UUID/approve with X-Admin-Key. Approval queues indexing; it does not
immediately guarantee search visibility. Reject or delete inappropriate records. Do not bulk
approve unreviewed Facebook data merely to fill the index.

```text
docker compose -f compose.yaml -f compose.live.yaml run --rm api python -m app.indexer --limit 100
docker compose -f compose.yaml -f compose.live.yaml run --rm api python -m app.live_smoke --source giu_official --question "QUESTION_SUPPORTED_BY_REVIEWED_CONTENT" --expected-content-id "REVIEWED_CONTENT_UUID"
```

Run ops/live_validation.sql with your DB client after replacing MODEL_ID. Confirm migration
004, vector extension, HNSW and GIN indexes, exact model ID, 1024 dimensions, no unreviewed hits,
and drained eligible index backlog. PostgreSQL maintains HNSW automatically on chunk INSERT;
no separate vector database or index-builder service is missing. Run ANALYZE chunks after a
large import. EXPLAIN (ANALYZE, BUFFERS) a representative retrieval query on staging: small
tables may legitimately use sequential scans. Measure filtered approximate-search recall
against exact search before tuning HNSW or changing pgvector versions.

Test an edited record returning to pending with old chunks removed, rejection followed by
approval, media-only records completing with zero chunks, source approval expiry hiding hits,
and deletion cascading through chunks/audit foreign keys according to the existing runbook.
Changing MODEL_REVISION must create new index state; it must never return old-model chunks.

For optional generated prose, set RAG_GENERATION_MODE=openai, OPENAI_API_KEY, an explicitly
supported OPENAI_CHAT_MODEL and EXTERNAL_LLM_APPROVED_SOURCES=giu_official only after external
processing approval. Recreate api and repeat the smoke test. Without these settings, local
semantic retrieval and cited extraction are fully usable. Manually check both grounded claims
and abstention; passing a literal-quote validator is not enough.

## 4. Automated daily updates and recovery

```text
docker compose -f compose.yaml -f compose.live.yaml --profile collection up -d scheduler
docker compose -f compose.yaml -f compose.live.yaml logs --tail 100 scheduler indexer
```

Use only this scheduler; do not also start the legacy `--profile live` worker or a second Apify
schedule. Default collection is at/after 03:00 UTC, independent of Cairo daylight saving. A
late restart attempts the current day once. Monitor daily_cycles and ingestion_runs externally;
alert on failed/partial runs, running cycles past the operational deadline, stale successful
collection, indexer errors/backlog, approval expiry and disk growth. Deploy that alerting service
in your infrastructure; writing status rows alone does not notify an operator.

Up to 100 recent posts per source may trigger separate comment runs. Budget per-run caps times
the number of runs, plus task storage and model/host costs; the cap is not a daily budget.
Zero results remain partial for manual interpretation. Run old-post comment reconciliation
separately with the existing bounded `app.reconcile` command when approved.

After resolving errors and any uncertain/running ingestion runs, explicitly retry today's
cycle (may start new paid runs for sources that previously succeeded):

```text
docker compose -f compose.yaml -f compose.live.yaml run --rm scheduler python -m app.scheduler --once --retry-failed
```

On staging, restart scheduler during waiting and verify no second successful cycle is dispatched.
Interrupt a bounded collection, reconcile its exact remote run and verify idempotent resumption.
Verify outage overlap and manually plan older backfill where needed. Never reset uncertain
markers just to make the scheduler proceed.

## 5. Evaluation and release gate

Create a private JSONL evaluation set of human-written English/Arabic/mixed questions, using
thread/time-disjoint held-out records. Each line follows this shape (replace all placeholders):

```json
{"id":"q001","language":"ar","source":"giu_official","question":"ما المعلومات المتاحة عن المصروفات؟","after":"2022-01-01T00:00:00+00:00","before":"2026-10-22T00:00:00+00:00","relevance":{"ACTUAL_CONTENT_UUID":2}}
```

Use relevance grades 0..3, positive IDs for human-judged supporting content, and empty relevance
for deliberately unanswerable questions. Do not label relevance from model output. The evaluator
uses content UUIDs, live retrieval and a repeatable-read corpus snapshot, reports recall/MRR/nDCG,
abstention, language slices and latency, and does not send questions to an external generator.

```text
docker compose -f compose.yaml -f compose.live.yaml run --rm -v "ABSOLUTE_EVALUATION_DIRECTORY:/evaluation" api python -m app.live_eval /evaluation/gold.jsonl --output /evaluation/results.json --k 5
```

Predeclare acceptance thresholds with your supervisor before evaluating; compare against the
existing baseline evaluations, assess confidence intervals by thread, and manually score generated
faithfulness/entailment and privacy leakage. No measured live scores are supplied in this package.

Run the full pytest suite in the existing disposable PostgreSQL CI service with all four
migrations applied. Do not point TEST_DATABASE_URL at production. Then complete the real-data
smoke test, failure/restart drills, hardware/load benchmark and backup/restore drill. Record
image digest, dependency freeze, model SHA, task build/input hashes, migration versions, test
results and approval references in the deployment record. Only then authorize production rollout.
