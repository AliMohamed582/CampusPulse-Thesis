"""Start local service first, from repository root, then: python tests/smoke_snapshot.py"""
import hashlib,json,sys
from pathlib import Path
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rag_client import ask_snapshot
import pandas as pd
data=Path("campuspulse_data.csv")
with urlopen("http://127.0.0.1:8765/health",timeout=120) as r: h=json.load(r)
base=dict(sources=h["sources"],after="2020-12-24",before="2026-11-22",snapshot_sha256=hashlib.sha256(data.read_bytes()).hexdigest(),limit=3)
cases=[
("scholarship eligibility",{"sources":["Official page"]},"retrieved"),
("مواعيد الباص",{"sources":["Students group"]},"retrieved"),
("Compare posts and comments by source",{},"answered"),
("قارن عدد المنشورات والتعليقات حسب المصدر",{},"answered"),
("registration schedule",{"sources":["Community group"],"after":"2026-10-01","before":"2026-11-01"},"retrieved"),
("مصاريف",{"sources":["Students group"],"after":"2026-10-01","before":"2026-11-01"},"retrieved"),
("How many comments?",{"sources":["Official page"]},"answered"),
("كم عدد التعليقات؟",{"sources":["Students group"]},"answered"),
("Is the new system good?",{},"insufficient"),
("هل النظام الجديد جيد؟",{},"insufficient"),
("How many students will enroll next year?",{},"insufficient"),
("كم طالب سيسجل العام القادم؟",{},"insufficient"),
("bus",{"after":"2010-01-01","before":"2010-02-01"},"insufficient")]
df=pd.read_csv(data)
print("Corpus:",{k:h[k] for k in ['posts','comments','passages','mode']})
for case_number,(question,filters,expected) in enumerate(cases,1):
 payload={**base,**filters,"question":question}
 r=ask_snapshot(payload)
 assert r["status"]==expected,f"case {case_number} status mismatch"
 if r["mode"]=="structured-count" and "compare" not in question.lower() and "قارن" not in question:
  expected_count=int(((df.type=="comment")&df.source.isin(payload["sources"])).sum())
  assert sum(r["counts"].values())==expected_count
 for c in r["citations"]:
  assert c["source"] in payload["sources"]
  assert pd.Timestamp(payload["after"])<=pd.Timestamp(c["date"])<pd.Timestamp(payload["before"])
 print("PASS case",case_number,r["status"],len(r["citations"]))
try: ask_snapshot({**base,"question":"bus","snapshot_sha256":"bad"})
except RuntimeError: print("PASS mismatch rejected")
else: raise AssertionError("Mismatched snapshots accepted")
