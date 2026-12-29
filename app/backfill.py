"""Create a reviewable monthly plan; dispatch only explicit approved windows."""
import argparse
import json
import os
from datetime import datetime,timezone
from pathlib import Path
from app.db import connect
from app.settings import apify_token, sources_path
from app.apify import Apify
from app.worker import collect,gate


def windows(start,end):
    if not start.tzinfo or not end.tzinfo or start>=end:
        raise ValueError('Expected increasing timezone-aware window')
    current=start
    while current<end:
        year=current.year+(current.month==12)
        month=1 if current.month==12 else current.month+1
        stop=min(datetime(year,month,1,tzinfo=timezone.utc),end)
        yield current,stop
        current=stop


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',required=True)
    p.add_argument('--start',default='2022-01-01T00:00:00+00:00')
    p.add_argument('--end',default=datetime.now(timezone.utc).isoformat())
    p.add_argument('--execute',action='store_true')
    p.add_argument('--max-windows',type=int,default=1)
    a=p.parse_args()
    plan=list(windows(datetime.fromisoformat(a.start),datetime.fromisoformat(a.end)))
    if not a.execute:
        print(json.dumps([{'source':a.source,'start':s.isoformat(),'end':e.isoformat()} for s,e in plan],indent=2))
        return
    if a.max_windows<1 or len(plan)>a.max_windows:
        raise ValueError('Explicit max-windows budget smaller than requested plan')
    entry=next(x for x in json.loads(sources_path().read_text()) if x['source_id']==a.source)
    cfg=entry['posts']; keys=cfg.get('date_input_keys')
    if not entry.get('enabled') or not keys or not cfg.get('date_contract_verified'):
        raise ValueError('Enable a verified date-input contract first')
    with connect() as db:
        if not db.execute('SELECT pg_try_advisory_lock(782333) AS locked').fetchone()['locked']:
            raise RuntimeError('Collection worker already active')
        source=db.execute('SELECT * FROM sources WHERE id=%s',(a.source,)).fetchone()
        gate(source,cfg)
        api=Apify(apify_token())
        for start,end in plan:
            run_id=collect(db,api,source,cfg,{keys['start']:start.isoformat(),keys['end']:end.isoformat()},
                    requested_from=start,requested_to=end)
            count=db.execute('SELECT count(*) AS n FROM content WHERE source_id=%s AND published_at>=%s AND published_at<%s',(a.source,start,end)).fetchone()['n']
            db.execute("INSERT INTO coverage_windows(source_id,start_at,end_at,run_id,status,observed_count,notes) VALUES(%s,%s,%s,%s,'partial',%s,'Successful dispatch is not complete coverage') ON CONFLICT(source_id,start_at,end_at) DO UPDATE SET run_id=excluded.run_id,status='partial',observed_count=excluded.observed_count",(a.source,start,end,run_id,count))
            db.commit()


if __name__=='__main__': main()
