"""Exercise deployed API authentication, real citations, and persisted retrieval audit."""
import argparse
import json
import os
import httpx


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--url',default='http://api:8000')
    p.add_argument('--source',required=True);p.add_argument('--question',required=True)
    p.add_argument('--expected-content-id',required=True)
    a=p.parse_args()
    if a.source=='synthetic': p.error('Select a real source')
    with httpx.Client(base_url=a.url,timeout=120) as client:
        assert client.get('/sources').status_code==401, 'Authentication gate failed'
        headers={'X-API-Key':os.environ['API_KEY']}
        response=client.post('/ask',headers=headers,json={'question':a.question,'source':a.source,'limit':10})
        response.raise_for_status();result=response.json()
        assert result['embedding_model'].startswith('BAAI/bge-m3@'), 'Demo vectors in live API'
        assert any(c['content_id']==a.expected_content_id for c in result['citations']), 'Expected reviewed evidence absent'
        assert all(c['source_id']==a.source and c.get('url') for c in result['citations']), 'Missing source provenance'
        response=client.get('/audit/'+result['query_id'],headers=headers)
        response.raise_for_status();audit=response.json()
        cited={str(h['chunk_id']) for h in audit['hits'] if h['cited']}
        assert cited=={c['id'] for c in result['citations']}, 'Citation/audit mismatch'
    print(json.dumps({'smoke':'passed','query_id':result['query_id'],'mode':result['mode']}))
