"""Optional TF-IDF/logistic topic baseline with signed feature contributions.

Input JSONL: document_id, thread_group, split(train/dev/test), text, label(0/1).
Labels must be approved human topic labels, NEVER inferred enrollment outcomes.
"""
import argparse
import json
from pathlib import Path


def validate_splits(rows):
    groups={}; ids=set()
    for row in rows:
        if row['document_id'] in ids: raise ValueError('Duplicate document')
        ids.add(row['document_id'])
        if row['split'] not in {'train','dev','test'} or row['label'] not in {0,1}:
            raise ValueError('Invalid split or binary label')
        previous=groups.setdefault(row['thread_group'],row['split'])
        if previous!=row['split']: raise ValueError('Thread/duplicate cluster leaks across splits')
    if not any(r['split']=='test' for r in rows): raise ValueError('Held-out test set required')
    if {r['label'] for r in rows if r['split']=='train'}!={0,1}: raise ValueError('Training needs both classes')


def train(rows,output):
    validate_splits(rows)
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import classification_report,brier_score_loss
    import sklearn
    training=[r for r in rows if r['split']=='train']; test=[r for r in rows if r['split']=='test']
    vectorizer=TfidfVectorizer(analyzer='char',ngram_range=(3,5),min_df=1,max_features=50000)
    x=vectorizer.fit_transform(r['text'] for r in training)
    model=LogisticRegression(C=1,max_iter=1000,random_state=17,class_weight='balanced').fit(x,[r['label'] for r in training])
    xt=vectorizer.transform(r['text'] for r in test); probs=model.predict_proba(xt)[:,1]
    names=vectorizer.get_feature_names_out(); explanations=[]
    for index,row in enumerate(test):
        contrib=xt[index].multiply(model.coef_[0]).tocoo()
        pairs=sorted(zip(contrib.col,contrib.data),key=lambda v:-abs(v[1]))[:10]
        explanations.append({'document_id':row['document_id'],'probability_uncalibrated':float(probs[index]),
            'intercept':float(model.intercept_[0]),'top_contributions':[{'feature':names[j],'contribution':float(value)} for j,value in pairs]})
    report={'model':'char-tfidf-logistic-v1','sklearn':sklearn.__version__,'random_seed':17,
        'classification':classification_report([r['label'] for r in test],model.predict(xt),output_dict=True,zero_division=0),
        'brier':brier_score_loss([r['label'] for r in test],probs),'explanations':explanations,
        'warning':'Associational topic model; contributions explain predictions, not enrollment causation.'}
    Path(output).write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--output',required=True)
    a=p.parse_args();train([json.loads(x) for x in Path(a.input).read_text(encoding='utf-8').splitlines() if x],a.output)
