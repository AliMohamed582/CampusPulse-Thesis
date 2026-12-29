# Apify collection and recovery runbook

## Actor selection and configuration

Candidates verified at the documentation level on 21 October 2026:

| Purpose | Actor | Contract to validate |
|---|---|---|
| Official page posts | `apify/facebook-posts-scraper` | URLs, result cap, time filters, post IDs and output timestamps |
| Public-group posts | `apify/facebook-groups-scraper` | Anonymous visibility, sort order/timeframe, stop depth and top-comment sampling |
| Comments/replies | `apify/facebook-comments-scraper` | Post URL inputs, caps, nested replies, stable comment IDs and parent relationships |

Use separate saved tasks per source/purpose so source attribution cannot be guessed from mixed results. The repository executes saved **task IDs**, not assumed actor input schemas. Input-schema web pages did not expose all dynamic fields during research, so `config/sources.json` mappings and `startUrls` are **candidate contracts, not verified payloads**. This is why `contract_verified=false` blocks dispatch.

In Apify Console, select the actor, create a task, enter the verified source URL using its current input form, set result/charge/runtime caps, choose a tested build where supported, and export its input JSON. Keep the exported input and an approved minimized output fixture in a private configuration store. Record actor ID, build ID, task ID, schema version and checksums. Do not place credentials or personal data in Git.

For a posts task, configure a rolling last-three-days window **in the saved task** if the selected actor supports it; the worker's `requested_from` is the intended window and does not itself filter remote results. If an actor has no suitable date filter, use a capped feed scan, filter locally for analysis, and mark the sampled range. Do not mistake a cap for full enumeration.

For comments, the worker supplies one post URL at a time under the validated input key. Add comments task configuration to both group sources after the same contract pilot. Default group configurations omit comments tasks until verified. `app/contracts.py` now provides recursive flattening using the configured child-array/field mapping; `config/actor-contract.example.json` is a synthetic example. Validate actual reply structure against the pinned actor build before enabling it; never flatten every reply into a top-level comment.

## Enable a source after Phase 0

1. Set the exact canonical URL, verified kind, approval reference, expiry and approved flag in `sources` through an administrator-controlled SQL migration/change. The code rejects `private_group` even if the approval flag is set.
2. Fill saved task IDs and mappings in `config/sources.json`. Make a minimized fixture pass `Item` validation and manually compare retrieved output with a permitted sample. Only then set `contract_verified=true` and `enabled=true`.
3. Set `APIFY_TOKEN` in a secret store; use environment injection locally. Set `LIVE_COLLECTION=true` only after approval. Disable LangSmith/external tracing for personal data.
4. Run a single cycle first: `docker compose run --rm worker python -c "from app.worker import daily; daily()"` (the service may require `--profile live` depending on Compose version).
5. Inspect run status, quality events, earliest/latest dates, rejected records and Apify charges. Review pending content before indexing. Run `docker compose --profile live up -d worker` for the simple 24-hour loop.

The loop runs immediately and then 24 hours after cycle completion, not at a fixed Cairo local time. For production replace it with one scheduled invocation of `daily()` at **03:00 UTC**; convert display times using `Africa/Cairo` including DST. Do not run both schedulers. A PostgreSQL advisory lock prevents overlapping workers. If using an Apify schedule instead, schedule saved tasks daily and run a dataset importer using the returned run IDs; do not concurrently use the application's task dispatcher.

## Daily and historical windows

Daily: overlap the posts scan by 72 hours to tolerate lag, upsert stable IDs, refresh comments on up to 100 posts from the previous 30 days, and store observed engagement snapshots. The caps are visible limitations: late comments on older posts and replies beyond actor depth can be missed. `app/reconcile.py` provides a bounded old-post refresh, oldest successful refresh first, for a separately scheduled weekly job. It defaults to a count-only plan and is not automatically enabled. Monthly stratified completeness assessment remains a research procedure.

Historical: use month-sized windows from 2022-01-01 only where the tested actor supports boundaries. Run one source/window at a time, overlap boundaries, deduplicate stable IDs, and log requested vs observed range. If sorting/filters are not supported, use a bounded chronological scan and report the reached depth. Stop on repeated access failure or budget exhaustion. A successful run is not proof of completeness. Store a monthly coverage register with status `not_attempted`, `observed_partial`, `inaccessible` or `verified_against_reference`; never label months “complete” without a defensible reference population.

The MVP stores requested run ranges and observed records; a detailed monthly coverage register is an operational CSV template in `config/coverage.csv`. `/coverage` reports min/max/count only and cannot detect gaps between them.

## Failure and resumption

GET polling/dataset calls retry 429 and selected 5xx/transport failures four times with 1/2/4-second delay. Production should add jitter and honor bounded `Retry-After`. The billable task-start POST is **never automatically retried**. A durable `uncertain` row is committed before dispatch. If the process crashes before recording the remote ID, inspect Apify runs by task/time and record the matching ID; if there is no run, explicitly mark the local attempt failed before retrying.

Known remote run IDs remain `running` after a transient failure. Resume that same run with `complete_run(db, api, local_run_id, actor_run_id, source_id, verified_config, parent_external_id)` in an administrator session. Replaying its dataset is safe for content and engagement identity. For comment runs preserve the post parent context from the original dispatch; record it in the operational incident ticket. Pending runs block further dispatch for that source until reconciled.

Dataset pagination increments by actual returned rows and stops on an empty page, not on a presumed actor maximum. Import only a terminal successful remote dataset. Per-record validation uses savepoints and stores reason codes without raw text. Missing parents, unknown dates or incompatible schema must be fixed/replayed, not silently filled with fabricated values. Empty or rejected runs are marked partial. SQL/network failures stop processing for recovery rather than treating the remainder as accepted.

Local `succeeded` means mapped records were ingested without validation rejects, **not** complete platform coverage. Monitor partial runs as well as failures. No disappearance-based deletion and no automated cookie/login/anti-blocking workaround is implemented.
