"""Local extractive evidence API for the prepared dashboard snapshot.
The existing app.main PostgreSQL service is unchanged; this adapter is the
tested no-database/no-model-download path for the same research snapshot.
Run on loopback only. The corpus is private and is not included in the repo.
"""
import os, hashlib, re
from typing import Literal
import numpy as np
from pathlib import Path
from functools import lru_cache
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import core
from app.nlp import split_text
from app.publication_safety import safe_text

app = FastAPI(title="Campus Pulse local evidence service", version="0.3.0")
DEFAULT_DATA = Path(__file__).resolve().parents[1] / "campuspulse_data.csv"


class Question(BaseModel):
    question: str = Field(min_length=3,max_length=1000)
    sources: list[str] = Field(min_length=1)
    after: str
    before: str
    snapshot_sha256: str
    limit: int = Field(default=5,ge=1,le=10)
    generate: bool = False
    retrieval: Literal["lexical","hybrid"] = "lexical"

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

@lru_cache(maxsize=2)
def index(path, digest):
    df = core.load(pd.read_csv(path,dtype={'id':str}))
    passages = []
    for row in df.itertuples():
        for i, text in enumerate(split_text(safe_text(row.text),160,30)):
            passages.append(dict(row=row.Index, passage=i, text=text))
    p = pd.DataFrame(passages)
    v = TfidfVectorizer(preprocessor=core.norm,analyzer="char_wb",ngram_range=(3,5),sublinear_tf=True)
    X = v.fit_transform(p.text)
    return df,p,v,X

def corpus():
    path = Path(os.environ.get("CAMPUSPULSE_DATA") or DEFAULT_DATA).expanduser().resolve()
    if not path.is_file(): raise HTTPException(503,"Prepared snapshot is missing.")
    digest=sha(path)
    return digest,index(str(path),digest)

@lru_cache(maxsize=2)
def load_semantic(path,digest,passages,stamp):
    from app.bge_gguf import MODEL_ID
    with np.load(path,allow_pickle=False) as z:
        if str(z["snapshot_sha256"]) != digest or str(z["model_id"]) != MODEL_ID:
            raise ValueError("Semantic index does not match the snapshot/model.")
        X=z["embeddings"]
    if X.shape!=(passages,1024) or not np.isfinite(X).all():
        raise ValueError("Invalid semantic index.")
    return X

def semantic_matrix(digest,passages):
    path=Path(os.getenv("CAMPUSPULSE_SEMANTIC_INDEX","private_semantic_index.npz")).resolve()
    if not path.is_file() or not os.getenv("BGE_GGUF_PATH"):
        raise HTTPException(503,"Optional semantic index/model unavailable. Build it or select lexical retrieval.")
    try: return load_semantic(str(path),digest,passages,path.stat().st_mtime_ns)
    except (ValueError,OSError,KeyError): raise HTTPException(409,"Semantic index does not match the snapshot/model.")

@app.get('/health')
def health():
    digest,(df,p,_,_)=corpus()
    return dict(snapshot_sha256=digest,posts=int((df.type=='post').sum()),comments=int((df.type=='comment').sum()),passages=len(p),mode="snapshot-extractive",sources=sorted(df.source.unique()),first=str(df.date.min()),last=str(df.date.max()))

@app.post('/ask')
def ask(q:Question):
    digest,(df,p,v,X)=corpus()
    if q.snapshot_sha256 != digest: raise HTTPException(409,"Dashboard and evidence service use different snapshots.")
    if not set(q.sources).issubset(set(df.source)): raise HTTPException(422,"Unknown source.")
    try:
        a,b=pd.Timestamp(q.after),pd.Timestamp(q.before)
        if a.tzinfo or b.tzinfo or a>=b: raise ValueError()
    except Exception: raise HTTPException(422,"Use increasing Cairo-local ISO date/time bounds.")
    d=df[df.source.isin(q.sources)&(df.date>=a)&(df.date<b)]
    question=core.norm(q.question)
    arabic=bool(re.search(r'[\u0600-\u06ff]',question))
    result=dict(mode="snapshot-extractive",citations=[],scope_records=len(d),retrieval=q.retrieval)
    def insufficient(reason):
        return dict(result, answer=("الأدلة غير كافية في الفترة والمصادر المحددة." if arabic else "Insufficient evidence in the selected sources and period.")+" "+reason, status="insufficient")
    if d.empty: return insufficient("No records match these filters.")
    # Numerical counts use the full filtered records, never the ranked hits.
    if re.fullmatch(r'(how many (posts|comments|records)( are (there|in the selection))?\??|كم عدد (المنشورات|التعليقات|السجلات)\s*[؟?]?)',question):
        kind='post' if re.search(r'posts|المنشورات',question) else 'comment' if re.search(r'comments|التعليقات',question) else None
        vals=d if kind is None else d[d.type==kind]
        counts=vals.groupby('source').size().to_dict()
        if arabic:
            noun={"post":"منشور","comment":"تعليق",None:"سجل"}[kind]
            answer=f"يوجد {len(vals):,} {noun} في السجلات المطابقة للمصادر والفترة المحددة."
        else:
            answer=f"{len(vals)} matching {'records' if kind is None else kind+'s'} in the selected corpus."
        return dict(result, mode="structured-count",status="answered",answer=answer,counts=counts)
    if re.fullmatch(r'(compare (posts and comments|record counts) by source\??|قارن عدد (المنشورات والتعليقات|السجلات) حسب المصدر[؟?]?)',question):
        counts=pd.crosstab(d.source,d.type).reindex(columns=['post','comment'],fill_value=0)
        if arabic:
            answer="؛ ".join(f"{s}: {r.post} منشور، {r.comment} تعليق" for s,r in counts.iterrows())
        else:
            answer="; ".join(f"{s}: {r.post} posts, {r.comment} comments" for s,r in counts.iterrows())
        return dict(result,mode="structured-count",status="answered",answer=answer,counts=counts.to_dict('index'))
    if re.search(r'next year|will enroll|forecast|predict|السنه القادمه|العام القادم|سيسجل|توقع',question):
        return insufficient("The corpus contains observed discussion, not enrollment outcomes or forecasts.")
    if re.search(r'how many|what (share|percentage)|كم عدد|نسبه|percent',question):
        return insufficient("Use the supported count questions or the dashboard's structured analytics.")
    if re.fullmatch(r'(is (it|the new system) good\??|هل (النظام الجديد|هذا) جيد[؟?]?)',question):
        return insufficient("Please specify the topic or service.")
    # Reuse dashboard search approach; score only non-ad records in the chosen scope.
    eligible=p.row.isin(d[~d.is_ad].index)
    ids=p.index[eligible]
    if not len(ids): return insufficient("No eligible passages.")
    scores=cosine_similarity(v.transform([question]),X[ids])[0]
    lex=sorted([(int(i),float(s)) for i,s in zip(ids,scores) if s>.08],key=lambda x:(-x[1],x[0]))
    channels={}; fused={}
    if q.retrieval=="hybrid":
        from app.bge_gguf import encoder,MODEL_ID
        dense_matrix=semantic_matrix(digest,len(p))
        try: query_vec=encoder(os.environ["BGE_GGUF_PATH"]).encode(q.question)
        except Exception: raise HTTPException(503,"Local semantic encoder could not be loaded.")
        dense=sorted([(int(i),float(s)) for i,s in zip(ids,dense_matrix[ids]@query_vec) if s>.55],key=lambda x:(-x[1],x[0]))
        for channel,hits in [('lexical',lex[:40]),('dense',dense[:40])]:
            for rank,(j,score) in enumerate(hits,1):
                fused[j]=fused.get(j,0.)+1/(60+rank)
                channels.setdefault(j,{})[channel+"_score"]=round(score,4)
        ranked=sorted(fused.items(),key=lambda x:(-x[1],x[0]))
        result['embedding_model']=MODEL_ID
    else:
        ranked=lex
    seen=set()
    for j,score in ranked:
        rec=p.loc[j]; row=df.loc[rec.row]
        if rec.row in seen: continue
        seen.add(rec.row)
        ident=hashlib.sha256(f"{row.source}|{row.type}|{row.id}".encode()).hexdigest()[:12]
        result['citations'].append(dict(reference=ident,source=row.source,date=row.date.isoformat(),kind=row.type,score=round(float(score),4),score_kind="RRF" if q.retrieval=="hybrid" else "TF-IDF cosine",excerpt=rec.text[:420],passage=int(rec.passage),**channels.get(j,{})))
        if len(seen)>=q.limit: break
    if not seen: return insufficient("No passage exceeded the retrieval threshold.")
    # No model-generated claims. Excerpts may show a question/claim rather than an answer.
    result.update(status="retrieved",answer=("تم العثور على مقتطفات ذات صلة؛ لا تمثل إجابة مؤكدة." if arabic else "Related evidence was retrieved; these excerpts do not establish a verified answer.")+
                 " "+", ".join(f"[{i}]" for i in range(1,len(seen)+1)))
    if q.generate:
        from app.local_generation import generate
        generated = generate(q.question,result['citations'])
        result['generation_status']=generated['status']
        if generated.get('model'): result['generation_model']=generated['model']
        if generated['status']=='generated':
            import copy
            claims=generated['claims']
            # Map original ranked citation numbers to displayed labels, preserving provenance.
            cited=sorted({c['citation'] for c in claims})
            mapping={old:i for i,old in enumerate(cited,1)}
            result['citations']=[result['citations'][i-1] for i in cited]
            result['claims']=[dict(c,citation=mapping[c['citation']]) for c in claims]
            result['mode']='snapshot-generated-draft'
            result['status']='generated'
            label='مسودة محلية للمراجعة:' if arabic else 'Local model draft for human review:'
            result['answer']=label+'\n'+'\n'.join(f"{c['statement']} [{mapping[c['citation']]}]" for c in claims)
            result['generation_note']='Exact source quotes and citation identifiers checked; semantic support requires human review.'
        else:
            result['generation_note']=generated['note']
            if generated['status']=='insufficient':
                result['status']='insufficient'
                result['mode']='snapshot-generation-abstention'
                result['answer']='الأدلة غير كافية في الفترة والمصادر المحددة.' if arabic else 'Insufficient evidence to draft a supported answer in the selected scope.'
    return result
