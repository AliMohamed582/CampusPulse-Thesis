import os
import secrets
import uuid
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from fastapi.responses import FileResponse
from pathlib import Path
from app.db import connect
from app.ingest import index_content
from app.rag import ask
from app.privacy import delete_tree

app = FastAPI(title='GIU Observational Research API', version='0.1.0')


@app.get('/',include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).parent/'static'/'index.html',headers={
        'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'",
        'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'})


@app.get('/dashboard.js',include_in_schema=False)
def dashboard_script():
    return FileResponse(Path(__file__).parent/'static'/'dashboard.js',media_type='text/javascript')


@app.get('/dashboard.css',include_in_schema=False)
def dashboard_style():
    return FileResponse(Path(__file__).parent/'static'/'dashboard.css',media_type='text/css')


def researcher(x_api_key: str = Header(default='')):
    expected = os.getenv('API_KEY','')
    if not expected or not secrets.compare_digest(x_api_key,expected):
        raise HTTPException(401,'Researcher key required')


def admin(x_admin_key: str = Header(default='')):
    expected = os.getenv('ADMIN_KEY','')
    if not expected or not secrets.compare_digest(x_admin_key,expected):
        raise HTTPException(403,'Administrator key required')


class Question(BaseModel):
    question: str = Field(min_length=3,max_length=1000)
    source: str | None = None
    after: datetime = datetime(2022,1,1,tzinfo=timezone.utc)
    before: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    limit: int = Field(default=5,ge=1,le=10)

    @model_validator(mode='after')
    def dates(self):
        if not self.after.tzinfo or not self.before.tzinfo or self.after >= self.before:
            raise ValueError('Use timezone-aware increasing date bounds')
        return self


@app.get('/health')
def health():
    return {'status':'alive','claim':'observational evidence only'}


@app.get('/ready', dependencies=[Depends(researcher)])
def ready():
    if os.getenv('DEPLOYMENT_MODE') == 'live':
        from app.preflight import check
        try:
            return check()
        except Exception:
            raise HTTPException(503, 'Live configuration, schema or vector index not ready')
    with connect() as db:
        db.execute('SELECT 1 FROM schema_migrations LIMIT 1')
    return {'database':'ready'}


@app.get('/sources', dependencies=[Depends(researcher)])
def sources():
    with connect() as db:
        return db.execute('SELECT id,name,kind,approved,last_success_at FROM sources ORDER BY id').fetchall()


@app.post('/ask', dependencies=[Depends(researcher)])
def answer(body: Question):
    from app.provider import generator_for
    if os.getenv('DEPLOYMENT_MODE') == 'live' and (not body.source or body.source == 'synthetic'):
        raise HTTPException(422, 'Select a real source in live deployment')
    try:
        generator, generator_id = generator_for(body.source)
    except ValueError:
        raise HTTPException(503, 'Generation configuration or source authorization incomplete')
    with connect() as db:
        return ask(db,body.question,body.source,body.after,body.before,body.limit,
                   approved_generator=generator,generator_id=generator_id)


@app.get('/audit/{query_id}', dependencies=[Depends(researcher)])
def audit(query_id: uuid.UUID):
    with connect() as db:
        query = db.execute('SELECT * FROM retrieval_queries WHERE id=%s',(query_id,)).fetchone()
        if not query:
            raise HTTPException(404,'Unknown query')
        return {'query':query,'hits':db.execute('SELECT * FROM retrieval_hits WHERE query_id=%s ORDER BY final_rank',(query_id,)).fetchall()}


@app.get('/coverage', dependencies=[Depends(researcher)])
def coverage():
    with connect() as db:
        return db.execute('''SELECT s.id,s.name,count(c.id) AS observed_records,
          min(c.published_at) AS earliest_observed,max(c.published_at) AS latest_observed,
          s.last_success_at FROM sources s LEFT JOIN content c ON c.source_id=s.id
          GROUP BY s.id ORDER BY s.id''').fetchall()


@app.get('/analytics/topics', dependencies=[Depends(researcher)])
def analytics(source: str = Query(...)):
    with connect() as db:
        rows = db.execute('''SELECT t->>'topic' AS topic,count(DISTINCT c.id) AS documents
          FROM content c JOIN sources s ON s.id=c.source_id
          CROSS JOIN LATERAL jsonb_array_elements(c.topics) t
          WHERE c.source_id=%s AND c.review_status='approved' AND s.approved AND s.approval_expires_at>now()
          GROUP BY t->>'topic' HAVING count(DISTINCT c.id)>=%s ORDER BY documents DESC''',
          (source,max(5,int(os.getenv('MIN_CELL_SIZE','5'))))).fetchall()
        denominator = db.execute("SELECT count(*) AS n FROM content c JOIN sources s ON s.id=c.source_id WHERE c.source_id=%s AND c.review_status='approved' AND s.approved AND s.approval_expires_at>now()",(source,)).fetchone()['n']
        return {'observed_reviewed_documents':denominator if denominator>=5 else None,'topics':rows,
                'warning':'Keyword mentions, not enrollment effects; small cells suppressed. Multiple topics per document.'}


@app.get('/admin/review', dependencies=[Depends(admin)])
def review_queue(limit: int = Query(20,ge=1,le=100)):
    with connect() as db:
        return db.execute("SELECT id,source_id,redacted_text FROM content WHERE review_status='pending' ORDER BY collected_at LIMIT %s",(limit,)).fetchall()


@app.post('/admin/content/{content_id}/approve', dependencies=[Depends(admin)])
def approve(content_id: uuid.UUID):
    with connect() as db:
        row = db.execute('SELECT normalized_text FROM content WHERE id=%s FOR UPDATE',(content_id,)).fetchone()
        if not row:
            raise HTTPException(404,'Unknown record')
        if os.getenv('INDEXING_MODE', 'sync') == 'sync':
            index_content(db,content_id,row['normalized_text'])
        db.execute("UPDATE content SET review_status='approved' WHERE id=%s",(content_id,))
        db.execute("INSERT INTO admin_audit(action,record_id) VALUES('privacy_approved',%s)",(content_id,))
    return {'approved':str(content_id)}


@app.delete('/admin/content/{content_id}', dependencies=[Depends(admin)])
def delete(content_id: uuid.UUID):
    with connect() as db:
        row = db.execute('SELECT id FROM content WHERE id=%s FOR UPDATE',(content_id,)).fetchone()
        if not row:
            raise HTTPException(404,'Unknown record')
        delete_tree(db,content_id)
    return {'deleted':str(content_id),'note':'Apply processor and backup deletion runbook too.'}


@app.post('/admin/content/{content_id}/reject', dependencies=[Depends(admin)])
def reject(content_id: uuid.UUID):
    with connect() as db:
        if not db.execute('SELECT id FROM content WHERE id=%s FOR UPDATE',(content_id,)).fetchone():
            raise HTTPException(404,'Unknown record')
        db.execute("UPDATE content SET review_status='rejected' WHERE id=%s",(content_id,))
        db.execute('DELETE FROM chunks WHERE content_id=%s',(content_id,))
        db.execute('DELETE FROM embedding_state WHERE content_id=%s',(content_id,))
        db.execute("INSERT INTO admin_audit(action,record_id) VALUES('review_rejected',%s)",(content_id,))
    return {'rejected':str(content_id)}
