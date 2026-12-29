"""Scenario calculator. Rates supplied as assumptions, never fetched or quoted live."""
import argparse
import json
from pathlib import Path


def estimate(c):
    for key in ['page_results','group_results','comment_results','page_per_1000','group_per_1000','comment_per_1000','reserve_fraction','hosting','annotation_hours','annotation_hourly']:
        if c[key]<0: raise ValueError('Negative scenario input')
    actors=sum(c[k+'_results']*c[k+'_per_1000']/1000 for k in ['page','group','comment'])
    total=actors*(1+c['reserve_fraction'])+c['hosting']+c['annotation_hours']*c['annotation_hourly']
    return {'actor_result_cost':round(actors,2),'total_assumed_usd':round(total,2),
            'excludes':'unpriced platform fees, tax, optional models and extras','rate_date':c.get('rate_date')}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('scenario');a=p.parse_args()
    print(json.dumps(estimate(json.loads(Path(a.scenario).read_text())),indent=2))
