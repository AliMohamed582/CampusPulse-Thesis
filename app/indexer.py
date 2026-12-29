"""Bounded, restart-safe reindexing of approved content; no automatic review approval."""
import argparse
import logging
import time
from app.db import connect
from app.ingest import index_content
from app.nlp import model_id

log = logging.getLogger('indexer')


def index_pending(limit=100):
    done = 0
    # One short batch per record. Row locks serialize edits/deletions and other indexers.
    with connect() as db:
        for _ in range(limit):
            with db.transaction():
                row = db.execute('''SELECT c.id,c.normalized_text,c.text_hash FROM content c
                  JOIN sources s ON s.id=c.source_id LEFT JOIN embedding_state e ON e.content_id=c.id
                  WHERE c.review_status='approved' AND s.approved AND s.approval_expires_at>now()
                  AND (e.content_id IS NULL OR e.text_hash<>c.text_hash OR e.embedding_model<>%s)
                  ORDER BY c.collected_at,c.id LIMIT 1 FOR UPDATE OF c SKIP LOCKED''', (model_id(),)).fetchone()
                if not row:
                    break
                index_content(db, row['id'], row['normalized_text'])
            db.commit()
            done += 1
    return done


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, default=100)
    parser.add_argument('--watch', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.limit <= 10000:
        parser.error('limit must be between 1 and 10000')
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            count = index_pending(args.limit)
            log.info('indexed_records=%d', count)
        except Exception as exc:
            log.error('index_failure=%s', type(exc).__name__)
            if not args.watch:
                raise SystemExit(1)
            count = 0
        if not args.watch:
            break
        time.sleep(30 if count < args.limit else 1)


if __name__ == '__main__':
    main()
