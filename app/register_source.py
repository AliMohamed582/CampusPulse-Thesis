"""Record an existing approval decision; this command does not obtain permission."""
import argparse
from datetime import datetime, timezone
from urllib.parse import urlparse
from app.db import connect


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--source',required=True)
    p.add_argument('--url',required=True)
    p.add_argument('--kind',choices=['page','public_group'],required=True)
    p.add_argument('--approval-ref',required=True)
    p.add_argument('--expires',required=True)
    a=p.parse_args()
    parsed=urlparse(a.url)
    expires=datetime.fromisoformat(a.expires)
    if parsed.scheme!='https' or parsed.hostname not in {'facebook.com','www.facebook.com'} or parsed.username:
        p.error('Use verified HTTPS Facebook source URL')
    if not expires.tzinfo or expires<=datetime.now(timezone.utc):
        p.error('Approval expiry must be a future timezone-aware timestamp')
    with connect() as db:
        if not db.execute('SELECT id FROM sources WHERE id=%s',(a.source,)).fetchone() or a.source=='synthetic':
            p.error('Expected an existing real source ID')
        db.execute('''UPDATE sources SET url=%s,kind=%s,approved=true,approval_ref=%s,
          approval_expires_at=%s WHERE id=%s''',(a.url,a.kind,a.approval_ref,expires,a.source))
    print('Existing approval recorded. Task contract and live collection gates remain separate.')
