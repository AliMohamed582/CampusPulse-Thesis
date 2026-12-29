"""Validate a locally exported actor sample without collecting or storing records."""
import argparse
import json
from pathlib import Path
from app.contracts import flatten
from app.ingest import Item
from app.settings import sources_path


def validate(rows, config, parent=None):
    accepted=invalid=0
    for row in rows:
        try:
            for item in flatten(row,config,parent):
                Item.model_validate(item)
                accepted+=1
        except (ValueError,TypeError,KeyError):
            invalid+=1
    return {'valid_items':accepted,'invalid_rows':invalid}


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('sample');p.add_argument('--source',required=True)
    p.add_argument('--kind',choices=['posts','comments'],default='posts');p.add_argument('--parent')
    a=p.parse_args()
    entry=next(e for e in json.loads(sources_path().read_text()) if e['source_id']==a.source)
    result=validate(json.loads(Path(a.sample).read_text(encoding='utf-8')),entry[a.kind],a.parent)
    print(json.dumps(result))
    raise SystemExit(0 if result['valid_items'] and not result['invalid_rows'] else 1)
