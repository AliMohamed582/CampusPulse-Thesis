CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE sources (
 id text PRIMARY KEY, name text NOT NULL, kind text NOT NULL CHECK (kind IN ('page','public_group','private_group','synthetic')),
 url text, approved boolean NOT NULL DEFAULT false, approval_ref text,
 approval_expires_at timestamptz, last_success_at timestamptz,
 CHECK (NOT approved OR (approval_ref IS NOT NULL AND approval_expires_at IS NOT NULL))
);
CREATE TABLE ingestion_runs (
 id uuid PRIMARY KEY, source_id text NOT NULL REFERENCES sources(id),
 task_id text, actor_run_id text, dataset_id text, actor_build text,
 started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 requested_from timestamptz, requested_to timestamptz,
 status text NOT NULL CHECK (status IN ('running','succeeded','partial','failed','uncertain')),
 accepted integer NOT NULL DEFAULT 0, rejected integer NOT NULL DEFAULT 0,
 error_code text, input_hash text
);
CREATE TABLE content (
 id uuid PRIMARY KEY, source_id text NOT NULL REFERENCES sources(id), external_id text NOT NULL,
 kind text NOT NULL CHECK (kind IN ('post','comment','reply')),
 parent_id uuid REFERENCES content(id) ON DELETE CASCADE,
 url text, published_at timestamptz NOT NULL, collected_at timestamptz NOT NULL DEFAULT now(),
 redacted_text text NOT NULL, normalized_text text NOT NULL, text_hash text NOT NULL,
 language text NOT NULL, topics jsonb NOT NULL DEFAULT '[]',
 review_status text NOT NULL DEFAULT 'pending' CHECK (review_status IN ('pending','approved','rejected')),
 etl_version text NOT NULL, run_id uuid NOT NULL REFERENCES ingestion_runs(id),
 UNIQUE(source_id,kind,external_id),
 CHECK ((kind='post' AND parent_id IS NULL) OR (kind<>'post' AND parent_id IS NOT NULL))
);
CREATE INDEX content_source_time ON content(source_id,published_at DESC);
CREATE INDEX content_parent ON content(parent_id);
CREATE INDEX content_hash ON content(text_hash);
CREATE TABLE engagement_snapshots (
 content_id uuid NOT NULL REFERENCES content(id) ON DELETE CASCADE,
 run_id uuid NOT NULL REFERENCES ingestion_runs(id), observed_at timestamptz NOT NULL DEFAULT now(),
 reactions integer CHECK(reactions>=0), comments integer CHECK(comments>=0), shares integer CHECK(shares>=0),
 PRIMARY KEY(content_id,run_id)
);
CREATE TABLE chunks (
 id uuid PRIMARY KEY, content_id uuid NOT NULL REFERENCES content(id) ON DELETE CASCADE,
 ordinal integer NOT NULL, text text NOT NULL, embedding vector(1024) NOT NULL,
 embedding_model text NOT NULL,
 search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple',text)) STORED,
 UNIQUE(content_id,ordinal)
);
CREATE INDEX chunk_fts ON chunks USING gin(search_vector);
CREATE INDEX chunk_vector ON chunks USING hnsw(embedding vector_cosine_ops);
CREATE INDEX chunk_parent ON chunks(content_id);
CREATE TABLE quality_events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, run_id uuid NOT NULL REFERENCES ingestion_runs(id),
 row_number integer, code text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE retrieval_queries (
 id uuid PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
 query_hash text NOT NULL, filters jsonb NOT NULL, embedding_model text NOT NULL,
 pipeline_version text NOT NULL, answer_mode text NOT NULL
);
CREATE TABLE retrieval_hits (
 query_id uuid NOT NULL REFERENCES retrieval_queries(id) ON DELETE CASCADE,
 chunk_id uuid NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
 lexical_score double precision, cosine_similarity double precision,
 lexical_rank integer, dense_rank integer, fusion_score double precision NOT NULL,
 final_rank integer NOT NULL, cited boolean NOT NULL DEFAULT false,
 PRIMARY KEY(query_id,chunk_id)
);
CREATE TABLE annotations (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 content_id uuid NOT NULL REFERENCES content(id) ON DELETE CASCADE,
 annotator_code text NOT NULL, codebook_version text NOT NULL,
 labels jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(content_id,annotator_code,codebook_version)
);
CREATE TABLE deletion_tombstones (
 source_id text NOT NULL REFERENCES sources(id), kind text NOT NULL, external_id text NOT NULL,
 deleted_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(source_id,kind,external_id)
);
CREATE TABLE admin_audit (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, action text NOT NULL,
 record_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO sources(id,name,kind) VALUES
 ('giu_students_2024','GIU Students 2024','public_group'),
 ('giu_community','German International University (GIU) Community','public_group'),
 ('giu_official','Official German International University (GIU)','page');
-- Group visibility is a provisional classification, not a verified fact. Disabled.
INSERT INTO sources(id,name,kind,approved,approval_ref,approval_expires_at)
 VALUES('synthetic','Synthetic demonstration, not GIU observations','synthetic',true,'synthetic-only','2099-01-01');
