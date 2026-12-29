# Live pipeline gap closure — 22 October 2026

This is an incremental implementation package. Existing schema, ETL, review workflow,
LangChain orchestration, retrieval fusion, dashboard, and thesis design are retained.
Code completion is not evidence of successful Facebook collection or production qualification.

| Requirement | Prior implementation | Missing element supplied | Remaining acceptance |
|---|---|---|---|
| Facebook through Apify | Saved-task HTTP adapter, pagination, contracts, gates, resume | Canonical APIFY_API_TOKEN alias, per-run spend cap, read-only credential/task preflight, local contract validator, source registration | Actual URLs, source permissions, actor task/build/input/output pilot; public groups independently validated |
| Real PostgreSQL population | Parameterized upserts, parent integrity, migrations, provenance | POSTGRES_* connections; live source approval command; migration 004 | Apply migrations and execute bounded real collection; inspect rejects and duplicates |
| Real embeddings | BGE-M3 implementation existed but image omitted dependencies | NLP image extras, explicit pinned download, shared cache, offline startup checks, batched embeddings | Download full SHA, validate multilingual quality and memory/latency |
| Real vector indexing | vector(1024), HNSW and FTS indexes, synchronous indexing | Deferred indexing service; content hash/model completion markers; atomic replacement; edit invalidation | Apply migration, review records, drain backlog, check SQL query plans and recall |
| Real RAG | Hybrid retrieval, citations, audit, optional injected generator | API generator selection and per-source external-processor allowlist; live source requirement; smoke/evaluation commands | Real relevance judgments; citation entailment review; optional account-supported OpenAI model |
| Daily updates | In-process 24-hour sleep, logged-but-swallowed failures | Durable UTC daily cycles, advisory locking, explicit failed-run retry, restart policies, partial/error propagation, window-based watermark | Start scheduler; monitor failures; prove restart/recovery and coverage on real source |

## Added/modified implementation locations

- Runtime configuration: `.env.live.example`, `app/settings.py`, `app/db.py`, `compose.live.yaml`, `Dockerfile`, `pyproject.toml`.
- Collection: `app/apify.py`, `app/worker.py`, `app/backfill.py`, `app/reconcile.py`, `app/resume.py`, `app/register_source.py`, `app/validate_contract.py`.
- Embeddings/indexing: `app/model_init.py`, `app/nlp.py`, `app/ingest.py`, `app/indexer.py`, `migrations/004_live_operations.sql`.
- Serving/operations: `app/provider.py`, `app/main.py`, `app/scheduler.py`, `app/preflight.py`, `ops/live_validation.sql`.
- Validation: `app/live_smoke.py`, `app/live_eval.py`, `tests/test_live.py`, and the deployment instructions below.

## Verified capabilities versus assumptions

On 22 October 2026, the [Apify saved-task API](https://docs.apify.com/api/v2/actor-task-runs-post)
documents task invocation, build selection and `maxTotalChargeUsd`. The adapter now sends
an explicit per-run cap and disables server restarts. A cap does not establish complete results;
actor input limits, account budgets, and repeated comment runs must also be budgeted.

The [Facebook Posts Scraper](https://apify.com/apify/facebook-posts-scraper) advertises public
page/profile posts, dates and engagement fields. This is vendor capability evidence, not a
successful GIU pilot. Its [input page](https://apify.com/apify/facebook-posts-scraper/input-schema)
did not expose the full dynamic input schema to this review. Consequently no unverified date
input names or fabricated GIU URLs are installed. Preserve the explicit per-task mappings.

The [BGE-M3 model card](https://huggingface.co/BAAI/bge-m3) supports SentenceTransformers use.
The [LangChain OpenAI integration](https://docs.langchain.com/oss/python/integrations/chat/openai)
and [OpenAI structured-output guide](https://developers.openai.com/api/docs/guides/structured-outputs)
support the optional structured generator path. Select a supported model in your account;
the repository does not assume model availability. `store=false` is requested but does not
replace a processor agreement or establish zero retention. No OpenAI key is needed for local
BGE embeddings or cited extractive RAG.

The Meta v19 announcement could not be re-read (HTTP 429). No new Meta permission claim is
made. The existing Phase 0 legal/access review remains a prerequisite: public visibility is
not authorization; private groups remain blocked; historical coverage since January 2022 is
not guaranteed. No cookies, login bypass, or private-group scraping was added.

## Operational limits retained deliberately

- Changed/new live text remains pending until a reviewer approves it. Name/identifier removal
  is not guaranteed by regex redaction; the approval queue is a required operational activity.
- The indexer locks one content row while embedding, commits per document, and retries after
  errors. A consistently failing oldest record can hold up the queue: alert, inspect and fix
  or reject it explicitly. This is a bounded single-host baseline, not a distributed job system.
- New model revisions require reindexing. Retrieval filters the exact model ID, so old vectors
  are not mixed with new query embeddings. Expect temporary reduced coverage during reindexing.
- Empty actor results are conservatively partial; they do not prove that no posts/comments
  exist. Failed/partial daily cycles require investigation and explicit retry. Interrupted
  cycles retain running status. Current-day startup catches up after the configured UTC hour;
  daily overlap uses the last successful requested window. Full missed historical coverage
  needs the existing backfill planner and coverage register.
- The scheduler performs at most one automatic attempt per UTC day. It is not exactly-once
  billing: ambiguous remote POST results still require the existing resume/reconciliation flow.
- Optional generation can fail on model/account incompatibility or network errors. Invalid
  structured claims use the existing extractive fallback; provider transport failures surface
  as API errors. Literal citation matching does not prove semantic entailment.
- Local Compose provides no TLS ingress or enterprise identity system. Keep the loopback
  binding; external exposure needs the existing security runbook, TLS, secrets management,
  restricted DB roles, encrypted backups, restore testing, and monitoring deployment.
- Facebook discussion remains observational. Neither retrieval nor generated answers establish
  enrollment influence; survey/other validation is still necessary.

## Completion checklist

- ✅ Already implemented: ingestion, ETL, review gating, PostgreSQL schema/HNSW, hybrid retrieval,
  citations and audit; now connected to real-model runtime, deferred indexing and durable daily scheduling.
- ✅ Requires credentials only: credential binding code is complete. Database authentication,
  Apify authenticated reads, and optional OpenAI calls still need valid credentials **after**
  the configuration, permission, model and deployment prerequisites below are satisfied.
- ✅ Requires real Facebook validation: source identity/visibility, permission, exact task
  contracts/builds, date boundaries, comments/replies, caps, pagination, missingness, bilingual
  retrieval relevance and citation correctness. These cannot be certified using synthetic fixtures.
- ✅ Requires manual deployment: provision host/database, set secrets and model SHA, download
  model, run migrations, record approvals, review content, activate scheduler, and deploy alerts/backups/TLS.
