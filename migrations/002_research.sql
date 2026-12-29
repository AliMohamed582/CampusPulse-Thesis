-- Optional consented validation dataset; no Facebook identity join.
CREATE TABLE survey_responses (
 respondent_code uuid PRIMARY KEY, consent_version text NOT NULL,
 collected_at timestamptz NOT NULL, cohort text NOT NULL,
 exposure_self_report smallint CHECK(exposure_self_report BETWEEN 1 AND 5),
 enrollment_intention smallint CHECK(enrollment_intention BETWEEN 1 AND 5),
 enrolled_self_report boolean, prior_preference smallint CHECK(prior_preference BETWEEN 1 AND 5),
 factors jsonb NOT NULL DEFAULT '{}'
);
CREATE VIEW research_documents AS
 SELECT c.id,c.source_id,c.kind,c.published_at,c.language,c.topics,c.etl_version,c.text_hash,
        c.review_status,c.run_id
 FROM content c JOIN sources s ON s.id=c.source_id
 WHERE c.review_status='approved' AND s.approved AND s.approval_expires_at>now();
