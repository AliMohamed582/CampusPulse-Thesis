"""Validated annotation contract and controlled de-identified feature export."""
import argparse
import json
from pathlib import Path
from typing import Literal
from pydantic import BaseModel,Field,field_validator
from app.nlp import TOPICS
from app.db import connect

Topic=Literal['tuition','scholarships','campus_life','satisfaction','careers','faculty',
              'facilities','administration','exchange','recognition']


class Annotation(BaseModel):
    topics: list[Topic]
    aspect_sentiment: dict[Topic,Literal['positive','negative','mixed','neutral','unclear']]=Field(default_factory=dict)
    intention: Literal['stated_positive','stated_negative','undecided','not_stated']
    uncertain: bool

    @field_validator('topics','aspect_sentiment')
    @classmethod
    def known_topics(cls,value):
        if not set(value).issubset(TOPICS):
            raise ValueError('Unknown codebook topic')
        return value


def export_features(db,source,path):
    # Do not export free text, media, external IDs, or survey responses.
    rows=db.execute('''SELECT f.*,root.id AS thread_group FROM research_features f
      LEFT JOIN LATERAL (WITH RECURSIVE ancestors AS (
        SELECT id,parent_id,kind FROM content WHERE id=f.document_id
        UNION SELECT p.id,p.parent_id,p.kind FROM content p JOIN ancestors a ON p.id=a.parent_id)
        SELECT id FROM ancestors WHERE kind='post' LIMIT 1) root ON true
      WHERE source_id=%s ORDER BY published_at,document_id''',(source,)).fetchall()
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8') as f:
        for row in rows:
            row.pop('nlp_features',None)  # Keywords can reveal free-text identifiers.
            f.write(json.dumps(row,default=str,ensure_ascii=False)+'\n')
    return len(rows)


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--source',required=True); p.add_argument('--output',required=True)
    a=p.parse_args()
    with connect() as db: print({'exported':export_features(db,a.source,a.output)})
