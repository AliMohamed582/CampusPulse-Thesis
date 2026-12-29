"""One durable attempt per UTC day; failed cycles require explicit operator retry.

No automatic repeated billable runs after failure. Interrupted runs retain their
uncertain/running markers and must be reconciled before --retry-failed.
"""
import argparse
import logging
import os
import time
from datetime import datetime, timezone
from app.db import connect
from app.worker import daily
from app.settings import validate_live


def tick(retry_failed=False, now=None):
    now = now or datetime.now(timezone.utc)
    hour = int(os.getenv('DAILY_UTC_HOUR', '3'))
    if not 0 <= hour <= 23:
        raise ValueError('DAILY_UTC_HOUR must be 0..23')
    if now.hour < hour:
        return 'not_due'
    with connect() as db:
        if not db.execute('SELECT pg_try_advisory_lock(782334) AS locked').fetchone()['locked']:
            return 'busy'
        try:
            row = db.execute('SELECT status FROM daily_cycles WHERE day=%s',(now.date(),)).fetchone()
            if row and (row['status']=='succeeded' or not retry_failed):
                return row['status']
            db.execute('''INSERT INTO daily_cycles(day,status) VALUES(%s,'running')
              ON CONFLICT(day) DO UPDATE SET status='running',started_at=now(),finished_at=NULL,
              error_code=NULL,attempts=daily_cycles.attempts+1''',(now.date(),))
            db.commit()
            status, error = 'succeeded', None
            try:
                daily()
            except Exception as exc:
                status, error = 'failed', type(exc).__name__
            db.execute('UPDATE daily_cycles SET status=%s,error_code=%s,finished_at=now() WHERE day=%s',
                       (status,error,now.date()))
            db.commit()
            return status
        finally:
            db.execute('SELECT pg_advisory_unlock(782334)')
            db.commit()


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--once',action='store_true')
    parser.add_argument('--retry-failed',action='store_true')
    args=parser.parse_args()
    if args.retry_failed and not args.once:
        parser.error('--retry-failed requires --once')
    validate_live()
    logging.basicConfig(level=logging.INFO)
    while True:
        result=tick(args.retry_failed)
        logging.info('daily_cycle=%s',result)
        if args.once:
            raise SystemExit(1 if result in {'failed','running'} else 0)
        time.sleep(30)
