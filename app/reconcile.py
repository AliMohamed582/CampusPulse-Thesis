"""Bounded old-post comment refresh; dry-run selection unless --execute."""
import argparse
import json
import os
from pathlib import Path
from app.db import connect
from app.settings import apify_token, sources_path
from app.apify import Apify
from app.worker import collect,gate


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',required=True)
    p.add_argument('--limit',type=int,default=20);p.add_argument('--older-than-days',type=int,default=30)
    p.add_argument('--execute',action='store_true');a=p.parse_args()
    if not 1<=a.limit<=100 or a.older_than_days<1: raise ValueError('Invalid reconciliation bounds')
    entry=next(x for x in json.loads(sources_path().read_text()) if x['source_id']==a.source)
    cfg=entry.get('comments')
    if not cfg: raise ValueError('Comments task contract required')
    with connect() as db:
        if not db.execute('SELECT pg_try_advisory_lock(782333) AS locked').fetchone()['locked']:
            raise RuntimeError('Collection worker already active')
        source=db.execute('SELECT * FROM sources WHERE id=%s',(a.source,)).fetchone()
        posts=db.execute('''SELECT c.external_id,c.url,max(r.finished_at) AS last_refreshed
          FROM content c LEFT JOIN ingestion_runs r ON r.source_id=c.source_id
          AND r.run_context->>'parent'=c.external_id AND r.status='succeeded'
          WHERE c.source_id=%s AND c.kind='post' AND c.url IS NOT NULL
          AND c.published_at<now()-(%s*interval '1 day')
          GROUP BY c.id ORDER BY last_refreshed ASC NULLS FIRST,c.published_at LIMIT %s''',
          (a.source,a.older_than_days,a.limit)).fetchall()
        if not a.execute:
            print(json.dumps({'source':a.source,'selected_count':len(posts),'execute':False}))
            return
        if not entry.get('enabled'): raise ValueError('Source configuration disabled')
        gate(source,cfg);api=Apify(apify_token())
        for post in posts:
            collect(db,api,source,cfg,{cfg['url_input_key']:[{'url':post['url']}]},post['external_id'])


if __name__=='__main__': main()
