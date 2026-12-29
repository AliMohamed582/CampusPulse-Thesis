"""Evaluate held-out rankings without requiring an external model or service."""
import argparse
import json
import math
from pathlib import Path


def retrieval_metrics(ranked,relevance,k=10):
    if k<1: raise ValueError('k must be positive')
    unique=list(dict.fromkeys(ranked))[:k]
    relevant={key for key,grade in relevance.items() if grade>0}
    gains=[relevance.get(key,0) for key in unique]
    dcg=sum((2**g-1)/math.log2(i+2) for i,g in enumerate(gains))
    ideal=sorted(relevance.values(),reverse=True)[:k]
    idcg=sum((2**g-1)/math.log2(i+2) for i,g in enumerate(ideal))
    return {'recall':len(set(unique)&relevant)/len(relevant) if relevant else None,
            'mrr':next((1/(i+1) for i,key in enumerate(unique) if key in relevant),0) if relevant else None,
            'ndcg':dcg/idcg if idcg else None,
            'correct_abstention':not unique if not relevant else None}


def aggregate(rows,k=10):
    scores=[retrieval_metrics(r['ranked'],r['relevance'],k) for r in rows]
    result={}
    for name in ['recall','mrr','ndcg','correct_abstention']:
        values=[s[name] for s in scores if s[name] is not None]
        result[name]=sum(values)/len(values) if values else None
    result['queries']=len(rows)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--k',type=int,default=10)
    a=p.parse_args();rows=[json.loads(line) for line in Path(a.input).read_text(encoding='utf-8').splitlines() if line]
    print(json.dumps({'overall':aggregate(rows,a.k),'by_language':{
        lang:aggregate([r for r in rows if r.get('language')==lang],a.k) for lang in sorted({r.get('language','und') for r in rows})}},indent=2))
