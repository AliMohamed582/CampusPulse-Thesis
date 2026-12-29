import json
import uuid
from pathlib import Path
from app.db import connect
from app.ingest import ingest_batch


def seed():
    with connect() as db:
        run = uuid.uuid4()
        db.execute("INSERT INTO ingestion_runs(id,source_id,status) VALUES(%s,'synthetic','running')",(run,))
        rows = json.loads(Path('fixtures/synthetic.json').read_text(encoding='utf-8'))
        accepted,rejected = ingest_batch(db,'synthetic',run,rows)
        db.execute("UPDATE ingestion_runs SET status=%s,accepted=%s,rejected=%s,finished_at=now() WHERE id=%s",('partial' if rejected else 'succeeded',accepted,rejected,run))
        print(json.dumps({'accepted':accepted,'rejected':rejected,'synthetic':True}))


if __name__ == '__main__':
    seed()
