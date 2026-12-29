"""Run held-out human judgments against the real retrieval path, without paid generation."""
import argparse
import hashlib
import json
import time
import uuid
from datetime import datetime
from pathlib import Path
from app.db import connect
from app.rag import retrieve
from app.nlp import model_id
from app.evaluate import aggregate


def run(rows, k=5):
    for row in rows:
        after,before=(datetime.fromisoformat(row[key]) for key in ('after','before'))
        if not after.tzinfo or not before.tzinfo or after>=before:
            raise ValueError('Evaluation dates must be timezone-aware and increasing')
        if not row['question'].strip() or not isinstance(row['relevance'],dict):
            raise ValueError('Question and relevance mapping required')
        for key,grade in row['relevance'].items():
            uuid.UUID(key)
            if type(grade) is not int or not 0<=grade<=3:
                raise ValueError('Relevance grades must be integers 0..3')
    results=[]
    with connect() as db:
        # A stable snapshot ensures one evaluation does not mix changing corpus versions.
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        fingerprint=hashlib.sha256()
        for row in db.execute('''SELECT c.id,c.text_hash,c.review_status,s.approved,s.approval_expires_at,
          ch.id AS chunk_id,ch.embedding_model FROM content c JOIN sources s ON s.id=c.source_id
          LEFT JOIN chunks ch ON ch.content_id=c.id ORDER BY c.id,ch.id'''):
            fingerprint.update(json.dumps(row,sort_keys=True,default=str).encode())
        for row in rows:
            if not row.get('source') or row['source']=='synthetic':
                raise ValueError('Real source required')
            start=time.perf_counter()
            _,hits=retrieve(db,row['question'],row['source'],datetime.fromisoformat(row['after']),
                            datetime.fromisoformat(row['before']),k)
            results.append({'id':row['id'],'language':row.get('language','und'),
                'ranked':[str(h['content_id']) for h in hits], 'relevance':row['relevance'],
                'latency_seconds':time.perf_counter()-start})
    return {'model':model_id(),'corpus_sha256':fingerprint.hexdigest(),'k':k,
            'overall':aggregate(results,k), 'by_language':{lang:aggregate([r for r in results if r['language']==lang],k)
                for lang in sorted({r['language'] for r in results})},'queries':results}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--output',required=True);p.add_argument('--k',type=int,default=5)
    a=p.parse_args()
    if not 1<=a.k<=10: p.error('k must be 1..10')
    rows=[json.loads(line) for line in Path(a.input).read_text(encoding='utf-8').splitlines() if line.strip()]
    if not rows: p.error('Human-labeled evaluation set must not be empty')
    Path(a.output).write_text(json.dumps(run(rows,a.k),indent=2),encoding='utf-8')
