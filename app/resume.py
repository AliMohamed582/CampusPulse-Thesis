"""Resume a recorded run without creating a second billable actor run."""
import argparse
import os
import uuid
from app.db import connect
from app.settings import apify_token, sources_path
from app.apify import Apify
from app.worker import complete_run,gate


def main():
    p=argparse.ArgumentParser()
    p.add_argument('run_id',type=uuid.UUID)
    p.add_argument('--remote-id',help='Only for an operator-reconciled uncertain dispatch')
    a=p.parse_args()
    with connect() as db:
        if not db.execute('SELECT pg_try_advisory_lock(782333) AS locked').fetchone()['locked']:
            raise RuntimeError('Collection worker already active')
        run=db.execute('SELECT * FROM ingestion_runs WHERE id=%s',(a.run_id,)).fetchone()
        if not run or run['status'] not in {'running','uncertain'}:
            raise ValueError('Expected an unresolved run')
        context=run['run_context']
        source=db.execute('SELECT * FROM sources WHERE id=%s',(run['source_id'],)).fetchone()
        gate(source,context['config'])
        remote=run['actor_run_id'] or a.remote_id
        if not remote or (run['actor_run_id'] and a.remote_id and remote!=a.remote_id):
            raise ValueError('Missing or conflicting remote run ID')
        api=Apify(apify_token())
        actual=api.get(f'actor-runs/{remote}')['data']
        if actual.get('actorTaskId')!=run['task_id']:
            raise ValueError('Remote task does not match recorded task ID')
        db.execute("UPDATE ingestion_runs SET actor_run_id=%s,status='running' WHERE id=%s",(remote,a.run_id))
        db.commit()
        complete_run(db,api,a.run_id,remote,run['source_id'],context['config'],context.get('parent'))


if __name__=='__main__': main()
