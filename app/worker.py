import hashlib
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from app.db import connect
from app.apify import Apify, ActorRunFailed
from app.ingest import ingest_batch
from app.contracts import flatten
from app.settings import apify_token, sources_path

log = logging.getLogger('ingestion')


def gate(source, config):
    if os.getenv('LIVE_COLLECTION') != 'true':
        raise ValueError('Live collection disabled')
    if source['kind'] not in {'page','public_group'} or not source['approved']:
        raise ValueError('Source not approved public content')
    if not source['approval_ref'] or not source['approval_expires_at'] or source['approval_expires_at'] <= datetime.now(timezone.utc):
        raise ValueError('Approval absent or expired')
    if not config.get('contract_verified') or not config.get('task_id'):
        raise ValueError('Task contract must pass pilot')


def collect(db, api, source, config, overrides=None, parent=None, requested_from=None, requested_to=None):
    gate(source,config)
    overrides = overrides or {}
    # Preserve an ambiguous run and stop this source until an operator reconciles it.
    prior = db.execute("SELECT * FROM ingestion_runs WHERE source_id=%s AND status IN ('running','uncertain') ORDER BY started_at LIMIT 1",(source['id'],)).fetchone()
    if prior:
        raise RuntimeError('Unresolved run: reconcile or resume via operator runbook')
    run_id = uuid.uuid4()
    start = datetime.now(timezone.utc)
    db.execute('''INSERT INTO ingestion_runs(id,source_id,task_id,status,input_hash,requested_from,requested_to,run_context)
      VALUES(%s,%s,%s,'uncertain',%s,%s,%s,%s::jsonb)''',(run_id,source['id'],config['task_id'],
      hashlib.sha256(json.dumps(overrides,sort_keys=True).encode()).hexdigest(),requested_from or start-timedelta(days=3),requested_to or start,
      json.dumps({'config':config,'parent':parent,'overrides':overrides})))
    db.commit()  # Durable marker BEFORE external side effect.
    remote = api.start(config['task_id'],overrides)
    db.execute("UPDATE ingestion_runs SET actor_run_id=%s,status='running' WHERE id=%s",(remote['id'],run_id))
    db.commit()
    complete_run(db,api,run_id,remote['id'],source['id'],config,parent)
    return run_id


def complete_run(db,api,run_id,remote_id,source_id,config,parent=None):
    try:
        remote = api.wait(remote_id)
    except ActorRunFailed:
        db.execute("UPDATE ingestion_runs SET status='failed',error_code='actor_terminal_failure',finished_at=now() WHERE id=%s",(run_id,))
        db.commit()
        raise
    dataset = remote['defaultDatasetId']
    accepted = rejected = 0
    batch = []
    offset = 0
    for row in api.items(dataset):
        for item in flatten(row,config,parent):
            batch.append(item)
            if len(batch) == 250:
                a,r = ingest_batch(db,source_id,run_id,batch,offset)
                accepted += a; rejected += r
                offset += len(batch)
                db.commit(); batch = []
    if batch:
        a,r = ingest_batch(db,source_id,run_id,batch,offset)
        accepted += a; rejected += r
    status = 'partial' if rejected or accepted==0 else 'succeeded'
    db.execute('''UPDATE ingestion_runs SET dataset_id=%s,actor_build=%s,status=%s,
      accepted=%s,rejected=%s,finished_at=now() WHERE id=%s''',
      (dataset,str(remote.get('buildId','unknown')),status,accepted,rejected,run_id))
    # Comment replays must not advance the post-collection watermark.
    if status == 'succeeded' and config.get('kind','post')=='post':
        db.execute('''UPDATE sources SET last_success_at=GREATEST(last_success_at,
          (SELECT requested_to FROM ingestion_runs WHERE id=%s)) WHERE id=%s''',(run_id,source_id))
    db.commit()
    return status


def daily():
    config = json.loads(sources_path().read_text())
    failures = 0
    enabled = [c for c in config if c.get('enabled')]
    if not enabled:
        raise ValueError('No enabled sources; daily cycle cannot be successful')
    with connect() as db:
        if not db.execute('SELECT pg_try_advisory_lock(782333) AS locked').fetchone()['locked']:
            raise RuntimeError('Another collection process owns the lock')
        try:
            api = Apify(apify_token())
            for source_config in config:
                if not source_config.get('enabled'):
                    continue
                source = db.execute('SELECT * FROM sources WHERE id=%s',(source_config['source_id'],)).fetchone()
                try:
                    cfg=source_config['posts']; overrides={}
                    now=datetime.now(timezone.utc)
                    after=(source['last_success_at'] or now)-timedelta(days=3)
                    if cfg.get('date_contract_verified') and cfg.get('date_input_keys'):
                        keys=cfg['date_input_keys']
                        overrides={keys['start']:after.isoformat(),keys['end']:now.isoformat()}
                    local_id = collect(db,api,source,cfg,overrides,requested_from=after,requested_to=now)
                    if db.execute('SELECT status FROM ingestion_runs WHERE id=%s',(local_id,)).fetchone()['status'] != 'succeeded':
                        failures += 1
                    comments = source_config.get('comments')
                    if comments:
                        posts = db.execute("SELECT external_id,url FROM content WHERE source_id=%s AND kind='post' AND published_at>=now()-interval '30 days' AND url IS NOT NULL ORDER BY published_at DESC LIMIT 100",(source['id'],)).fetchall()
                        for post in posts:
                            local_id = collect(db,api,source,comments,{comments['url_input_key']:[{'url':post['url']}]},post['external_id'])
                            if db.execute('SELECT status FROM ingestion_runs WHERE id=%s',(local_id,)).fetchone()['status'] != 'succeeded':
                                failures += 1
                except Exception as exc:
                    db.rollback()
                    failures += 1
                    # No payload/token/exception messages in logs.
                    log.error('source=%s error_type=%s',source_config['source_id'],type(exc).__name__)
        finally:
            db.execute('SELECT pg_advisory_unlock(782333)')
            db.commit()
    if failures:
        raise RuntimeError('Collection incomplete; inspect ingestion_runs and quality_events')


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    if os.getenv('LIVE_COLLECTION') != 'true':
        raise SystemExit('Live collection disabled; use app.seed for synthetic data')
    # Every 24 hours from process start, UTC; production use one scheduled job at 03:00 UTC.
    while True:
        daily()
        time.sleep(86400)
