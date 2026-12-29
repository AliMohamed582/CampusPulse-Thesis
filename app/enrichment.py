"""Transparent candidate features; no sentiment or student identity inference."""
from collections import Counter
import re
from app.nlp import normalize

STOP={'the','a','an','and','of','to','is','in','for','هل','في','من','على','و','عن'}
ORGANIZATIONS={'GIU':['giu','german international university','الجامعة الالمانية الدولية']}


def enrich(text):
    normalized=normalize(text)
    tokens=re.findall(r'\w+',normalized)
    counts=Counter(t for t in tokens if t not in STOP and len(t)>1)
    return {
        'version':'enrichment-baseline-1',
        'keywords':[{'term':t,'count':n} for t,n in counts.most_common(12)],
        'entities':[{'canonical':name,'type':'ORG','evidence':phrase,'method':'gazetteer'}
            for name,phrases in ORGANIZATIONS.items() for phrase in phrases
            if re.search(r'(?<!\w)'+re.escape(phrase)+r'(?!\w)',normalized)],
        'spam_candidate':bool(len(tokens)>20 and max(counts.values(),default=0)/len(tokens)>.4),
        'spam_action':'review_only',
        'sentiment':'not_assessed',
        'emoji_preserved':True,
    }


def near_duplicate(a,b,threshold=.85):
    """Character-trigram Jaccard baseline; cluster candidates, never delete automatically."""
    def grams(s):
        s=normalize(s)
        return {s[i:i+3] for i in range(max(0,len(s)-2))}
    x,y=grams(a),grams(b)
    score=len(x&y)/len(x|y) if x|y else float(normalize(a)==normalize(b))
    return {'score':score,'candidate':score>=threshold,'method':'character-trigram-jaccard'}
