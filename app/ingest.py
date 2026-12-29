import hashlib
import json
import uuid
import os
from datetime import datetime, timezone
from urllib.parse import urlparse
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Literal
from app.nlp import ETL_VERSION, redact, normalize, language, topics, split_text, embed, embed_many, model_id, vector_literal
from app.enrichment import enrich


class Item(BaseModel):
    external_id: str = Field(min_length=1, max_length=256)
    kind: Literal['post', 'comment', 'reply'] = 'post'
    parent_external_id: str | None = None
    parent_kind: Literal['post', 'comment', 'reply'] | None = None
    text: str = Field(default='', max_length=50000)
    published_at: datetime
    url: str | None = None
    reactions: int | None = Field(default=None, ge=0)
    comments: int | None = Field(default=None, ge=0)
    shares: int | None = Field(default=None, ge=0)
    media_urls: list[str] = Field(default_factory=list,max_length=20)

    @model_validator(mode='after')
    def content_present(self):
        if not self.text.strip() and not self.media_urls:
            raise ValueError('Text or media URL required')
        return self

    @field_validator('media_urls')
    @classmethod
    def media_links(cls, values):
        if any(urlparse(v).scheme!='https' or not urlparse(v).hostname or urlparse(v).username for v in values):
            raise ValueError('Media URLs must be HTTPS without credentials')
        return values

    @field_validator('published_at')
    @classmethod
    def aware_date(cls, value):
        if value.tzinfo is None or value > datetime.now(timezone.utc):
            raise ValueError('timestamp must be timezone aware and not future')
        return value

    @field_validator('url')
    @classmethod
    def safe_url(cls, value):
        if value is not None:
            parsed = urlparse(value)
            if parsed.scheme != 'https' or parsed.hostname not in {'www.facebook.com','facebook.com','example.invalid'} or parsed.username:
                raise ValueError('unapproved provenance URL')
        return value


def ingest_item(db, source, run, item):
    if db.execute('SELECT 1 FROM deletion_tombstones WHERE source_id=%s AND kind=%s AND external_id=%s',
                  (source, item.kind, item.external_id)).fetchone():
        return False
    parent = None
    if item.kind != 'post':
        expected = 'post' if item.kind == 'comment' else item.parent_kind
        if expected not in ({'post'} if item.kind=='comment' else {'comment','reply'}) or not item.parent_external_id:
            raise ValueError('missing parent')
        found = db.execute('SELECT id FROM content WHERE source_id=%s AND kind=%s AND external_id=%s',
                           (source, expected, item.parent_external_id)).fetchone()
        if not found:
            raise ValueError('parent not ingested')
        parent = found['id']
    clean = redact(item.text)
    normalized = normalize(clean)
    digest = hashlib.sha256(clean.encode()).hexdigest()
    existing = db.execute('SELECT id,text_hash,review_status FROM content WHERE source_id=%s AND kind=%s AND external_id=%s FOR UPDATE',
                          (source, item.kind, item.external_id)).fetchone()
    cid = existing['id'] if existing else uuid.uuid4()
    changed = not existing or existing['text_hash'] != digest
    review = 'approved' if source == 'synthetic' else 'pending' if changed else existing['review_status']
    db.execute('''INSERT INTO content(id,source_id,external_id,kind,parent_id,url,published_at,
      redacted_text,normalized_text,text_hash,language,topics,review_status,etl_version,run_id)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
      ON CONFLICT(source_id,kind,external_id) DO UPDATE SET
      url=excluded.url,parent_id=excluded.parent_id,published_at=excluded.published_at,
      redacted_text=excluded.redacted_text,normalized_text=excluded.normalized_text,
      text_hash=excluded.text_hash,language=excluded.language,topics=excluded.topics,
      review_status=excluded.review_status,etl_version=excluded.etl_version,run_id=excluded.run_id,collected_at=now()''',
      (cid,source,item.external_id,item.kind,parent,item.url,item.published_at,clean,normalized,digest,
       language(item.text),json.dumps(topics(normalized)),review,ETL_VERSION,run))
    media=item.media_urls if os.getenv('RETAIN_MEDIA_URLS')=='true' else []
    db.execute('UPDATE content SET media_urls=%s::jsonb,nlp_features=%s::jsonb WHERE id=%s',
               (json.dumps(media),json.dumps(enrich(clean)),cid))
    db.execute('INSERT INTO etl_events(run_id,content_id,stage,version,outcome) VALUES(%s,%s,%s,%s,%s)',
               (run,cid,'normalize_enrich',ETL_VERSION,'changed' if changed else 'unchanged'))
    db.execute('''INSERT INTO engagement_snapshots(content_id,run_id,reactions,comments,shares)
      VALUES(%s,%s,%s,%s,%s) ON CONFLICT(content_id,run_id) DO NOTHING''',
      (cid,run,item.reactions,item.comments,item.shares))
    if changed:
        db.execute('DELETE FROM chunks WHERE content_id=%s', (cid,))
        db.execute('DELETE FROM embedding_state WHERE content_id=%s', (cid,))
    # Live data is indexed only after explicit privacy review.
    indexed = db.execute('SELECT 1 FROM chunks WHERE content_id=%s AND embedding_model=%s LIMIT 1', (cid,model_id())).fetchone()
    if review == 'approved' and (changed or not indexed) and os.getenv('INDEXING_MODE', 'sync') == 'sync':
        index_content(db, cid, normalized)
    return True


def index_content(db, cid, text):
    chunks = split_text(text)
    vectors = embed_many(chunks)
    db.execute('DELETE FROM chunks WHERE content_id=%s', (cid,))
    for ordinal, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
        start=ordinal*130
        db.execute('INSERT INTO chunks(id,content_id,ordinal,text,embedding,embedding_model,word_start,word_end) VALUES(%s,%s,%s,%s,%s::vector,%s,%s,%s)',
                   (uuid.uuid4(),cid,ordinal,chunk,vector_literal(vector),model_id(),start,start+len(chunk.split())))
    db.execute('''INSERT INTO embedding_state(content_id,text_hash,embedding_model,chunk_count)
      SELECT id,text_hash,%s,%s FROM content WHERE id=%s
      ON CONFLICT(content_id) DO UPDATE SET text_hash=excluded.text_hash,
      embedding_model=excluded.embedding_model,chunk_count=excluded.chunk_count,indexed_at=now()''',
      (model_id(),len(chunks),cid))


def ingest_batch(db, source, run, rows, row_offset=0):
    accepted = rejected = 0
    for number, row in enumerate(rows):
        try:
            with db.transaction():  # Savepoint: one bad record cannot poison batch.
                accepted += int(ingest_item(db, source, run, Item.model_validate(row)))
        except (ValueError, TypeError):
            rejected += 1
            db.execute('INSERT INTO quality_events(run_id,row_number,code) VALUES(%s,%s,%s)',
                       (run,row_offset+number,'invalid_record_or_parent'))
    return accepted, rejected
