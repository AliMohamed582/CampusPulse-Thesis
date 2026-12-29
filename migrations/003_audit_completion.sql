-- Additive migration: retain existing databases and prior migration checksums.
ALTER TABLE content ADD COLUMN media_urls jsonb NOT NULL DEFAULT '[]';
ALTER TABLE content ADD COLUMN nlp_features jsonb NOT NULL DEFAULT '{}';
ALTER TABLE content ADD COLUMN first_seen_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE ingestion_runs ADD COLUMN run_context jsonb NOT NULL DEFAULT '{}';
ALTER TABLE chunks ADD COLUMN word_start integer;
ALTER TABLE chunks ADD COLUMN word_end integer;
ALTER TABLE retrieval_hits ADD COLUMN reranker_score double precision;
ALTER TABLE retrieval_queries ADD COLUMN reranker_model text;
ALTER TABLE retrieval_queries ADD COLUMN generator_model text;
CREATE TABLE etl_events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 run_id uuid NOT NULL REFERENCES ingestion_runs(id),
 content_id uuid REFERENCES content(id) ON DELETE CASCADE,
 stage text NOT NULL, version text NOT NULL, outcome text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX etl_events_run ON etl_events(run_id);
CREATE TABLE coverage_windows (
 source_id text NOT NULL REFERENCES sources(id), start_at timestamptz NOT NULL,
 end_at timestamptz NOT NULL, run_id uuid REFERENCES ingestion_runs(id),
 status text NOT NULL CHECK(status IN ('planned','partial','inaccessible','reference_verified')),
 observed_count integer, reference_count integer, notes text,
 PRIMARY KEY(source_id,start_at,end_at), CHECK(start_at<end_at)
);
CREATE FUNCTION enforce_content_parent() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE p content;
BEGIN
 IF TG_OP='UPDATE' AND (OLD.source_id<>NEW.source_id OR OLD.kind<>NEW.kind)
    AND EXISTS(SELECT 1 FROM content WHERE parent_id=OLD.id) THEN
   RAISE EXCEPTION 'Cannot change source or kind of a record with descendants';
 END IF;
 IF NEW.parent_id IS NOT NULL THEN
   SELECT * INTO p FROM content WHERE id=NEW.parent_id;
   IF NOT FOUND OR p.source_id<>NEW.source_id OR NEW.id=NEW.parent_id THEN
     RAISE EXCEPTION 'Invalid parent source or self reference';
   END IF;
   IF (NEW.kind='comment' AND p.kind<>'post') OR
      (NEW.kind='reply' AND p.kind NOT IN ('comment','reply')) THEN
     RAISE EXCEPTION 'Invalid parent kind';
   END IF;
   IF EXISTS(WITH RECURSIVE ancestors AS (
      SELECT id,parent_id FROM content WHERE id=NEW.parent_id
      UNION SELECT c.id,c.parent_id FROM content c JOIN ancestors a ON c.id=a.parent_id)
      SELECT 1 FROM ancestors WHERE id=NEW.id) THEN
      RAISE EXCEPTION 'Parent cycle';
   END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER content_parent_guard BEFORE INSERT OR UPDATE OF parent_id,source_id,kind
 ON content FOR EACH ROW EXECUTE FUNCTION enforce_content_parent();
CREATE VIEW research_features AS
SELECT c.id AS document_id,c.source_id,c.kind,c.parent_id,c.published_at,c.collected_at,
 c.language,c.text_hash,c.etl_version,c.run_id,c.nlp_features,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='tuition') AS tuition,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='scholarships') AS scholarships,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='campus_life') AS campus_life,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='satisfaction') AS satisfaction,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='careers') AS careers,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='faculty') AS faculty,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='facilities') AS facilities,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='administration') AS administration,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='exchange') AS exchange,
 EXISTS(SELECT 1 FROM jsonb_array_elements(c.topics) t WHERE t->>'topic'='recognition') AS recognition
FROM content c JOIN sources s ON s.id=c.source_id
WHERE c.review_status='approved' AND s.approved AND s.approval_expires_at>now();
