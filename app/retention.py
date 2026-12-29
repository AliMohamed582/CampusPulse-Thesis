"""Dry-run by default; explicit institution-approved policy reference required to apply."""
import argparse
from app.db import connect
from app.privacy import delete_tree


def retention(db,pending_days=14,audit_days=30,apply=False,policy_ref=None):
    if pending_days<1 or audit_days<1: raise ValueError('Retention days must be positive')
    if apply and not policy_ref: raise ValueError('Approved policy reference required')
    rows=db.execute("SELECT id FROM content WHERE review_status='pending' AND first_seen_at<now()-(%s*interval '1 day')",(pending_days,)).fetchall()
    count=db.execute("SELECT count(*) AS n FROM retrieval_queries WHERE created_at<now()-(%s*interval '1 day')",(audit_days,)).fetchone()['n']
    if apply:
        for row in rows: delete_tree(db,row['id'])
        db.execute("DELETE FROM retrieval_queries WHERE created_at<now()-(%s*interval '1 day')",(audit_days,))
    return {'pending_roots':len(rows),'expired_query_audits':count,'applied':apply,'policy_ref':policy_ref,
            'manual_actions':'Apify raw datasets, approved-study expiry, exports and backups remain separately managed'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');p.add_argument('--policy-ref')
    p.add_argument('--pending-days',type=int,default=14);p.add_argument('--audit-days',type=int,default=30)
    a=p.parse_args()
    with connect() as db: print(retention(db,a.pending_days,a.audit_days,a.apply,a.policy_ref))
