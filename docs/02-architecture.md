# Architecture, storage and traceability

## System and trust boundaries

```mermaid
flowchart LR
  F[Approved public Facebook sources] --> A[Apify saved tasks]
  A --> D[Restricted temporary actor datasets]
  S[Daily scheduler] --> W[Python worker]
  D --> W
  W --> Q[Validate and redact; quarantine]
  Q --> P[(PostgreSQL provenance and content)]
  P --> H[Human privacy review]
  H --> E[Local embedding service]
  E --> V[(pgvector and full-text indexes)]
  R[Authenticated researcher] --> API[FastAPI]
  API --> V
  V --> LC[LangChain retrieval and cited extracts]
  LC --> AU[(Retrieval audit)]
  LC --> R
```

```mermaid
flowchart TD
  Tick[24-hour trigger] --> Gate{Source approval and contract valid?}
  Gate -- no --> Stop[Skip and record operator action]
  Gate -- yes --> Lock[Single-worker advisory lock]
  Lock --> Mark[Commit uncertain dispatch marker]
  Mark --> Start[Start saved task once]
  Start --> Poll[Persist run ID and poll]
  Poll --> Pages[Paginate completed dataset]
  Pages --> Validate[Map fields and validate each record]
  Validate --> Upsert[Upsert source-kind-external ID]
  Validate --> Reject[Quality event without raw text]
  Upsert --> Review[Pending privacy review for new or changed content]
  Review --> Index[Approved chunks and embeddings]
  Upsert --> Metrics[Append engagement observation]
  Metrics --> Refresh[Refresh comments on recent posts]
  Refresh --> Report[Record partial or successful status]
```

```mermaid
erDiagram
  sources ||--o{ ingestion_runs : authorizes
  sources ||--o{ content : contains
  ingestion_runs ||--o{ content : last_processes
  ingestion_runs ||--o{ quality_events : reports
  ingestion_runs ||--o{ engagement_snapshots : observes
  content ||--o{ content : parent
  content ||--o{ engagement_snapshots : measured_at
  content ||--o{ chunks : indexed_as
  content ||--o{ annotations : labeled_by
  retrieval_queries ||--o{ retrieval_hits : records
  chunks ||--o{ retrieval_hits : retrieved
  sources ||--o{ deletion_tombstones : suppresses_reingest
  content {
    uuid id PK
    text source_id FK
    text external_id UK
    text kind
    uuid parent_id FK
    timestamptz published_at
    text redacted_text
    text text_hash
    text review_status
  }
  chunks {
    uuid id PK
    uuid content_id FK
    int ordinal
    vector embedding
    text embedding_model
    tsvector search_vector
  }
  survey_responses {
    uuid respondent_code PK
    text consent_version
    smallint exposure_self_report
    smallint enrollment_intention
  }
```

`survey_responses` is intentionally not joined to Facebook authors. `admin_audit` records action/record ID without copying content. The executable SQL in `migrations/` is authoritative; the diagram emphasizes relationships rather than listing every column.

## Storage decision matrix

| Option | Strength | Cost/tradeoff | Decision |
|---|---|---|---|
| PostgreSQL + pgvector | Transactions, constraints, joins, JSONB, provenance and vectors together | ANN tuning and bilingual lexical analysis need care | Choose for bachelor-scale system |
| MongoDB | Flexible nested actor outputs | Cross-record research integrity/joins and analytics need more discipline | Not needed; JSONB accommodates evolving metadata |
| Elasticsearch | Advanced lexical search, analyzers, scale | Second cluster, index consistency and deletion complexity | Add only after measured search requirements justify it |
| Dedicated vector store | High-throughput vector operations | More synchronization, access-control and deletion paths | Defer; benchmark pgvector first |

This is a design decision, not a universal performance claim. Use parameterized SQL; never have an LLM generate executable SQL for this service.

## Schema and integrity

`content` unifies posts, comments and replies, with uniqueness on **source + kind + external ID**. Different sources or kinds can share an external ID without collision. The ingest function resolves a parent within the same source; parent-first ordering is mandatory. Missing parents become quality events instead of orphan records. Comments reference posts; replies name their parent kind explicitly. A normalized importer may defer out-of-order replies for a second pass after parents arrive.

Actor output is an untrusted contract. Missing counts remain SQL NULL, not zero. Publication time and collection time are distinct. Engagement snapshots measure counts at collection time and cannot reconstruct historical engagement trajectories. Do not infer deletions from an item absent in a later feed; use verified removal/rights requests.

Full raw JSON is deliberately not persisted locally. Apify temporarily holds the raw dataset under restricted credentials; purge it under the retention policy. Migration 003 adds opt-in media URL retention; OCR and reaction breakdowns still require a reviewed extension. Media downloads and author profile harvesting are outside the default implementation. Preserve content changes by hash and run linkage; this skeleton stores only the current redacted version. For immutable longitudinal snapshots add a restricted revision table after retention approval.

## Query/index strategy

Source/time B-tree supports scoped cohort queries, parent indexes support deletion/navigation, and text hash supports duplicate analysis. GIN indexes lexical search using PostgreSQL `simple` configuration after Arabic normalization; it does not provide Arabic morphology or BM25. HNSW cosine index supports approximate vector search; SQL orders by raw vector distance. Source/model/date filtering can lower ANN recall. Compare filtered ANN results to exact scans; tune `hnsw.ef_search` or use exact scans for small scoped corpora. Do not promise HNSW speedups without an execution plan and benchmark.

For the MVP cap candidates at 40 per channel and diversify to one chunk per content record. Cross-source duplicates are retained with provenance; research exports should carry duplicate clusters for split control. At scale batch embeddings, pool database connections, precompute monthly/topic aggregates, and monitor vacuum/index memory. Do not partition simply because data is social media.

## Audit semantics

A query stores a question hash (not raw user text), filters, model identifier, pipeline version and answer mode. Each candidate stores lexical/dense ranks and scores, reciprocal-rank fusion score and selection flag. Citations contain the current chunk and text hash. Query hashes can still leak through guessing; restrict and expire them.

Reindexing or deletion removes dependent retrieval hits by cascade; past answers are not persisted. This intentionally favors deletion over permanent replay. For a thesis reproducibility snapshot, freeze an approved de-identified corpus, manifest and evaluation outputs with a finite retention policy. Never preserve identifiable deleted evidence solely for reproducibility.
