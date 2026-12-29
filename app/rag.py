import hashlib
import json
import uuid
import os
from langchain_core.runnables import RunnableLambda
from app.nlp import normalize, embed, vector_literal, model_id


def fuse(lexical, dense, k=60):
    hits = {}
    for channel, rows in [('lexical',lexical),('dense',dense)]:
        for rank, row in enumerate(rows,1):
            key = str(row['id'])
            hit = hits.setdefault(key, {**row, 'fusion_score':0.0, 'lexical_rank':None,
                                       'dense_rank':None, 'lexical_score':None,'cosine_similarity':None})
            hit[channel+'_rank'] = rank
            hit['lexical_score' if channel=='lexical' else 'cosine_similarity'] = row['score']
            hit['fusion_score'] += 1/(k+rank)
    return sorted(hits.values(), key=lambda h:(-h['fusion_score'],str(h['id'])))


def retrieve(db, question, source, after, before, limit):
    common = ''' FROM chunks ch JOIN content c ON c.id=ch.content_id
      JOIN sources s ON s.id=c.source_id
      LEFT JOIN LATERAL (WITH RECURSIVE lineage AS (
        SELECT id,parent_id,external_id,kind FROM content WHERE id=c.id
        UNION SELECT p.id,p.parent_id,p.external_id,p.kind FROM content p JOIN lineage l ON p.id=l.parent_id)
        SELECT external_id AS root_post_id FROM lineage WHERE kind='post' LIMIT 1) ancestry ON true
      WHERE c.review_status='approved' AND s.approved
      AND s.approval_expires_at>now() AND ch.embedding_model=%s
      AND (%s::text IS NULL OR c.source_id=%s) AND c.published_at>=%s AND c.published_at<%s '''
    fields = '''ch.id,ch.content_id,ch.text,ch.word_start,ch.word_end,c.external_id,c.kind,c.parent_id,c.url,
      c.source_id,s.name AS source_name,c.published_at,c.text_hash,ancestry.root_post_id,
      CASE WHEN c.kind IN ('comment','reply') THEN c.external_id ELSE NULL END AS comment_id'''
    params = (model_id(),source,source,after,before)
    lexical = db.execute('SELECT '+fields+", ts_rank_cd(ch.search_vector,plainto_tsquery('simple',%s)) AS score"+
        common+" AND ch.search_vector @@ plainto_tsquery('simple',%s) ORDER BY score DESC,ch.id LIMIT 40",
        (normalize(question),*params,normalize(question))).fetchall()
    vector = vector_literal(embed(question))
    dense = db.execute('SELECT '+fields+',1-(ch.embedding <=> %s::vector) AS score'+common+
        ' ORDER BY ch.embedding <=> %s::vector,ch.id LIMIT 40',(vector,*params,vector)).fetchall()
    # Uncalibrated demo gate: avoid unrelated hash candidates; research threshold needs validation.
    dense = [row for row in dense if row['score'] > 0.05]
    ranked = fuse(lexical,dense)
    if os.getenv('RERANKER_MODEL'):
        if not os.getenv('RERANKER_REVISION'):
            raise ValueError('Pin RERANKER_REVISION before enabling reranking')
        from app.rerank import rerank
        ranked=rerank(question,ranked)
    selected, seen = [], set()
    for row in ranked:
        if row['content_id'] not in seen:
            selected.append(row)
            seen.add(row['content_id'])
        if len(selected) == limit:
            break
    return ranked, selected


def evidence_answer(hits):
    if not hits:
        return {'answer':'Insufficient retrieved evidence in the selected corpus.', 'citations':[], 'mode':'extractive'}
    citations = [{k:str(v) if k in {'id','content_id','parent_id','published_at'} and v is not None else v
                  for k,v in row.items() if k != 'score'} for row in hits]
    answer = 'Observed discussion excerpts; these do not establish enrollment influence.\n' + '\n'.join(
        f'[{i}] {row["text"][:600]}' for i,row in enumerate(hits,1))
    return {'answer':answer,'citations':citations,'mode':'extractive'}


def ask(db, question, source, after, before, limit=5, approved_generator=None, generator_id=None):
    # LangChain orchestration with deterministic grounded output; no external LLM required.
    chain = RunnableLambda(lambda _: retrieve(db,question,source,after,before,limit))
    ranked, selected = chain.invoke(question)
    result = (RunnableLambda(evidence_answer)).invoke(selected)
    cited_ids={str(h['id']) for h in selected}
    if approved_generator is not None and selected:
        if not generator_id:
            raise ValueError('Generator provenance ID required')
        from app.generation import build_generation_chain,validate_draft
        try:
            draft=build_generation_chain(approved_generator).invoke({'question':question,
                'evidence_json':json.dumps([{'id':str(h['id']),'text':h['text']} for h in selected])})
            validate_draft(draft,selected)
            cited_ids={c.citation_id for c in draft.claims}
            result['citations']=[c for c in result['citations'] if str(c['id']) in cited_ids]
            result['answer']='Insufficient evidence.' if draft.insufficient_evidence else '\n'.join(
                f'{c.statement} [{c.citation_id}]' for c in draft.claims)
            result['mode']='generated'
        except (ValueError,TypeError):
            result['mode']='extractive_fallback'
    qid = uuid.uuid4()
    db.execute('''INSERT INTO retrieval_queries(id,query_hash,filters,embedding_model,pipeline_version,answer_mode)
      VALUES(%s,%s,%s::jsonb,%s,%s,%s)''', (qid,hashlib.sha256(question.encode()).hexdigest(),
      json.dumps({'source':source,'after':str(after),'before':str(before),'limit':limit}),model_id(),'rrf60-v2',result['mode']))
    db.execute('UPDATE retrieval_queries SET reranker_model=%s,generator_model=%s WHERE id=%s',
               (os.getenv('RERANKER_MODEL','')+'@'+os.getenv('RERANKER_REVISION','') if os.getenv('RERANKER_MODEL') else None,generator_id,qid))
    for rank,row in enumerate(ranked,1):
        db.execute('''INSERT INTO retrieval_hits(query_id,chunk_id,lexical_score,cosine_similarity,
          lexical_rank,dense_rank,fusion_score,final_rank,cited) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
          (qid,row['id'],row['lexical_score'],row['cosine_similarity'],row['lexical_rank'],row['dense_rank'],row['fusion_score'],rank,str(row['id']) in cited_ids))
        db.execute('UPDATE retrieval_hits SET reranker_score=%s WHERE query_id=%s AND chunk_id=%s',
                   (row.get('reranker_score'),qid,row['id']))
    result['query_id'] = str(qid)
    result['embedding_model'] = model_id()
    return result
