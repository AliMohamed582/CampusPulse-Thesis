"""Optional local multilingual cross-encoder; model evaluation required."""
import math
import os
from functools import lru_cache


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import CrossEncoder
    name=os.environ['RERANKER_MODEL']; revision=os.environ['RERANKER_REVISION']
    return CrossEncoder(name,revision=revision,max_length=512)


def rerank(question,hits,predict=None):
    if not hits: return []
    predict=predict or encoder().predict
    scores=predict([(question,h['text']) for h in hits])
    if len(scores)!=len(hits) or not all(math.isfinite(float(s)) for s in scores):
        raise ValueError('Invalid reranker result')
    result=[{**h,'reranker_score':float(s)} for h,s in zip(hits,scores)]
    return sorted(result,key=lambda h:(-h['reranker_score'],str(h['id'])))
