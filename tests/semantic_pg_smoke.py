"""Local integration test on a deterministic, real-data subset.

Requires an EMPTY disposable loopback PostgreSQL database, pgvector,
authorized local snapshot, and the optional pinned BGE GGUF model.
The test grants temporary fixture-level approvals solely in that database.
No claim of university authorization, production ingestion or full coverage.
"""
import hashlib, json, os, sys, time, uuid, subprocess
from pathlib import Path
from datetime import datetime,timezone,timedelta
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import core
from app.db import connect
from app.migrate import migrate
from app.ingest import Item,ingest_item,index_content
from app.nlp import normalize,redact,model_id
from app.snapshot_api import safe_text
SOURCE={'Official page':'giu_official','Community group':'giu_community','Students group':'giu_students_2024'}

def key(s): return hashlib.sha256(str(s).encode()).hexdigest()

def main():
    u=urlparse(os.environ['DATABASE_URL'])
    if os.getenv('CAMPUSPULSE_TEST_DB')!='1' or u.hostname not in ('127.0.0.1','localhost'):
        raise RuntimeError('Explicit disposable loopback database required.')
    migrate()
    f=core.load(pd.read_csv('campuspulse_data.csv',dtype={'id':str})); 
    chosen=[]
    for source in SOURCE:
        posts=f[(f.source==source)&(f.type=='post')&~f.is_ad].sort_values('date',ascending=False)
        hits=posts[posts.text.str.contains(r'scholarship|transport|bus|registration|منح|الباص|مصاريف',case=False,regex=True)]
        posts=pd.concat([hits.head(5),posts.head(5)]).drop_duplicates('id')
        comments=f[(f.source==source)&(f.type=='comment')&f.post_id.isin(posts.post_id)&~f.is_ad].sort_values('date',ascending=False).head(6)
        chosen.append(pd.concat([posts,comments]))
    small=pd.concat(chosen)
    count=0; t=time.monotonic()
    with connect() as db:
        if db.execute('select count(*) as n from content').fetchone()['n']:
            raise RuntimeError('Refusing to populate a nonempty database.')
        for source,sid in SOURCE.items():
            run=uuid.uuid4()
            # This is a temporary fixture authorization in a private local test,
            # not evidence of an actual consent or institutional approval.
            db.execute("UPDATE sources SET approved=true,approval_ref='local-test-only; not institutional approval',approval_expires_at=now()+interval '1 day' WHERE id=%s",(sid,))
            db.execute("INSERT INTO ingestion_runs(id,source_id,status,finished_at) VALUES(%s,%s,'succeeded',now())",(run,sid))
            for row in small[small.source==source].sort_values('type',ascending=False).itertuples():
                parent=key(row.post_id) if row.type=='comment' else None
                item=Item(external_id=key(row.post_id) if row.type=='post' else key(row.id),kind=row.type,parent_external_id=parent,
                    text=safe_text(row.text),published_at=row.date.tz_localize('Africa/Cairo').to_pydatetime())
                assert ingest_item(db,sid,run,item)
                rowid=db.execute('SELECT id,normalized_text FROM content WHERE source_id=%s AND external_id=%s AND kind=%s',(sid,item.external_id,row.type)).fetchone()
                db.execute("UPDATE content SET review_status='approved' WHERE id=%s",(rowid['id'],))
                index_content(db,rowid['id'],rowid['normalized_text'])
                count+=1
                if count%10==0:print('Indexed real records:',count,'elapsed',round(time.monotonic()-t,1),flush=True)
        print('Database:',db.execute('select version()').fetchone()['version'])
        print('Vector extension:',db.execute("select extversion from pg_extension where extname='vector'").fetchone()['extversion'])
        print('Migrations:',db.execute('select count(*) as n from schema_migrations').fetchone()['n'])
        print('Actual subset:',db.execute('select kind,count(*) from content group by kind order by kind').fetchall())
        print('Actual passages:',db.execute('select count(*) as n from chunks').fetchone()['n'])
        print('Embedding:',model_id())
        print('Rows by source:',db.execute('select source_id,count(*) from content group by source_id order by source_id').fetchall())
    env=os.environ.copy(); token=uuid.uuid4().hex+uuid.uuid4().hex;env['API_KEY']=token;env['RAG_GENERATION_MODE']='extractive'
    server=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8766'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def get(path,payload=None):
        r=Request('http://127.0.0.1:8766'+path,data=json.dumps(payload).encode() if payload else None,
            headers={'X-API-Key':token,'Content-Type':'application/json'})
        with urlopen(r,timeout=120) as resp: return json.load(resp)
    try:
        for _ in range(30):
            try: assert get('/ready')['database']=='ready';break
            except Exception: time.sleep(1)
        else: raise RuntimeError('Original API was not ready.')
        print('PASS original FastAPI readiness',flush=True)
        tests=[('scholarships','giu_official','2020-01-01T00:00:00Z','2026-12-01T00:00:00Z',True),
               ('مواعيد الباص','giu_students_2024','2026-09-01T00:00:00Z','2026-12-01T00:00:00Z',True),
               ('registration','giu_community','2026-09-01T00:00:00Z','2026-12-01T00:00:00Z',True),
               ('scholarships','giu_official','2010-01-01T00:00:00Z','2011-01-01T00:00:00Z',False)]
        for question,source,after,before,expect in tests:
            a=get('/ask',dict(question=question,source=source,after=after,before=before,limit=3))
            cit=a['citations'];assert bool(cit)==expect
            assert all(c['source_id']==source and pd.Timestamp(after)<=pd.Timestamp(c['published_at'])<pd.Timestamp(before) for c in cit)
            audit=get('/audit/'+a['query_id'])
            assert sum(bool(h['cited']) for h in audit['hits'])==len(cit)
            print('PASS',question,source,'citations',len(cit),'actual dates',[c['published_at'][:10] for c in cit],
                  'dense hits',sum(h['dense_rank'] is not None for h in audit['hits']),'lexical hits',sum(h['lexical_rank'] is not None for h in audit['hits']),flush=True)
    finally: server.terminate();server.wait(timeout=15)
if __name__=='__main__':main()
