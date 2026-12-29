"""Read-only operational checks; --apify never starts a paid actor."""
import argparse
import json
import os
import math
from pathlib import Path
from app.db import connect
from app.nlp import model_id, embed, vector_literal
from app.settings import validate_live, apify_token, sources_path


def check(model=False, apify=False):
    validate_live()
    with connect() as db:
        applied={r['version'] for r in db.execute('SELECT version FROM schema_migrations').fetchall()}
        required={p.name for p in Path('migrations').glob('*.sql')}
        if not required <= applied:
            raise ValueError('Apply all migrations')
        if not db.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone():
            raise ValueError('pgvector missing')
        if not db.execute("SELECT 1 FROM pg_indexes WHERE tablename='chunks' AND indexdef ILIKE '%hnsw%'").fetchone():
            raise ValueError('HNSW index missing')
    if model:
        vector_literal(embed('مصروفات الجامعة university tuition'))
    if apify:
        cap=float(os.getenv('APIFY_MAX_RUN_USD','0'))
        if not math.isfinite(cap) or cap<=0:
            raise ValueError('Set a positive per-run spend cap')
        from app.apify import Apify
        from app.worker import gate
        api=Apify(apify_token())
        entries=[e for e in json.loads(sources_path().read_text()) if e.get('enabled')]
        if not entries:
            raise ValueError('No enabled sources')
        with connect() as db:
            for entry in entries:
                source=db.execute('SELECT * FROM sources WHERE id=%s',(entry['source_id'],)).fetchone()
                for name in ('posts','comments'):
                    cfg=entry.get(name)
                    if not cfg:
                        continue
                    gate(source,cfg)
                    task=api.get('actor-tasks/'+cfg['task_id'])['data']
                    if task['id'] != cfg['task_id']:
                        raise ValueError('Use canonical saved-task ID')
    return {'checks':'passed','embedding_model':model_id(),'model_loaded':model,'apify_tasks_read':apify}


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--model',action='store_true');p.add_argument('--apify',action='store_true')
    a=p.parse_args()
    try:
        print(json.dumps(check(a.model,a.apify)))
    except Exception as exc:
        print(json.dumps({'checks':'failed','error_type':type(exc).__name__}))
        raise SystemExit(1)
