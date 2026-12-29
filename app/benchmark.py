"""Local API latency probe; does not establish corpus recall or production capacity."""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
import httpx


def main():
    p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8000/health')
    p.add_argument('--requests',type=int,default=50);p.add_argument('--concurrency',type=int,default=2)
    a=p.parse_args()
    if urlparse(a.url).hostname not in {'localhost','127.0.0.1'}: raise ValueError('Probe is local-only')
    if not 1<=a.requests<=1000 or not 1<=a.concurrency<=20: raise ValueError('Invalid load limits')
    def one(_):
        start=time.perf_counter()
        try:
            with httpx.Client(timeout=10) as c: status=c.get(a.url).status_code
        except httpx.HTTPError: status=0
        return time.perf_counter()-start,status
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=a.concurrency) as pool: results=list(pool.map(one,range(a.requests)))
    elapsed=time.perf_counter()-start;latencies=sorted(x[0] for x in results)
    print(json.dumps({'requests':a.requests,'concurrency':a.concurrency,'successful':sum(s==200 for _,s in results),
        'p50_seconds':latencies[len(latencies)//2],'p95_seconds':latencies[min(len(latencies)-1,int(.95*len(latencies)))],
        'throughput_rps':a.requests/elapsed,'warning':'Liveness endpoint only; no query/database SLO established.'},indent=2))


if __name__=='__main__': main()
