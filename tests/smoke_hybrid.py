"""Actual snapshot hybrid checks, with metadata-only results suitable for reporting."""
import hashlib,json,sys,time,os
from pathlib import Path
from urllib.request import urlopen
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rag_client import ask_snapshot
with urlopen('http://127.0.0.1:8765/health',timeout=120) as r: h=json.load(r)
base=dict(sources=h['sources'],after='2020-12-24',before='2026-11-22',snapshot_sha256=h['snapshot_sha256'],limit=3,retrieval='hybrid')
cases=[
('scholarship eligibility',{'sources':['Official page']},'retrieved'),
('مواعيد الباص',{'sources':['Students group']},'retrieved'),
('registration schedule',{'sources':['Community group'],'after':'2026-10-01','before':'2026-11-01'},'retrieved'),
('مصاريف',{'sources':['Students group'],'after':'2026-10-01','before':'2026-11-01'},'retrieved'),
('How many comments?',{'sources':['Official page']},'answered'),
('قارن عدد المنشورات والتعليقات حسب المصدر',{},'answered'),
('Is the new system good?',{},'insufficient'),
('كم طالب سيسجل العام القادم؟',{},'insufficient'),
('How many students will enroll next year?',{},'insufficient'),
('bus',{'after':'2010-01-01','before':'2010-02-01'},'insufficient'),
('scholarship eligibility',{'sources':['Official page'],'generate':True},None),
('مواعيد الباص',{'sources':['Students group'],'generate':True},None),
('كم طالب سيسجل العام القادم؟',{'generate':True},'insufficient')]
private=[]
for question,filters,expected in cases:
 p={**base,**filters,'question':question}; t=time.monotonic()
 r=ask_snapshot(p)
 if expected: assert r['status']==expected,(question,r['status'])
 for c in r['citations']:
  assert c['source'] in p['sources']
  assert pd.Timestamp(p['after'])<=pd.Timestamp(c['date'])<pd.Timestamp(p['before'])
 if os.getenv('CAMPUSPULSE_PRIVATE_TEST_RESULTS'):
  private.append(dict(question=question,filters=p,result=r))
  Path(os.environ['CAMPUSPULSE_PRIVATE_TEST_RESULTS']).write_text(json.dumps(private,ensure_ascii=False,indent=2))
 if r['status']=='generated':
  assert all(c['quote'] in r['citations'][c['citation']-1]['excerpt'] for c in r['claims'])
 if question=='How many comments?': assert r['counts']=={'Official page':1477}
 if r['status']=='retrieved' and not p.get('generate'): assert len(r['citations'])==3 and all(c['score_kind']=='RRF' for c in r['citations'])
 print(json.dumps(dict(question=question,sources=p['sources'],after=p['after'],before=p['before'],scope=r['scope_records'],mode=r['mode'],status=r['status'],generation_status=r.get('generation_status'),answer=r['answer'] if r['status']!='generated' else '[Generated draft withheld; direct quote validation passed]',citations=[{k:c[k] for k in ('source','date','kind','score_kind','score','reference')}|{k:c[k] for k in ('dense_score','lexical_score') if k in c} for c in r['citations']],seconds=round(time.monotonic()-t,2)),ensure_ascii=False),flush=True)
print('PASS hybrid smoke checks',flush=True)
