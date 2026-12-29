-- Completion marker also covers reviewed media-only records with zero text chunks.
CREATE TABLE embedding_state (
    content_id uuid PRIMARY KEY REFERENCES content(id) ON DELETE CASCADE,
    text_hash text NOT NULL,
    embedding_model text NOT NULL,
    indexed_at timestamptz NOT NULL DEFAULT now(),
    chunk_count integer NOT NULL CHECK (chunk_count >= 0)
);
CREATE TABLE daily_cycles (
    day date PRIMARY KEY,
    status text NOT NULL CHECK (status IN ('running','succeeded','failed')),
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    attempts integer NOT NULL DEFAULT 1,
    error_code text
);
