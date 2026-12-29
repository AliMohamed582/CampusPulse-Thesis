"""Saved task adapter: validate task inputs/output mapping in a paid pilot first."""
import time
import httpx
import random
import os
import math


class ActorRunFailed(RuntimeError):
    pass


class Apify:
    def __init__(self, token, client=None):
        self.client = client or httpx.Client(base_url='https://api.apify.com/v2/',
            headers={'Authorization':'Bearer '+token},timeout=60)

    def get(self, path, params=None):
        for attempt in range(4):
            try:
                response = self.client.get(path,params=params)
                if response.status_code != 429 and response.status_code < 500:
                    response.raise_for_status()
                    return response.json()
                response.raise_for_status()
            except (httpx.TransportError,httpx.HTTPStatusError) as exc:
                if isinstance(exc,httpx.HTTPStatusError) and exc.response.status_code not in {429,500,502,503,504}:
                    raise
                if attempt==3:
                    raise
                retry_after=exc.response.headers.get('Retry-After','') if isinstance(exc,httpx.HTTPStatusError) else ''
                delay=min(60,float(retry_after)) if retry_after.isdigit() else 2**attempt+random.random()
                time.sleep(delay)

    def start(self, task_id, overrides):
        # Never blindly retry POST: timeout may mean a paid run already started.
        params={'timeout':1800,'memory':int(os.getenv('APIFY_MEMORY_MB','1024')),'restartOnError':'false'}
        cap=os.getenv('APIFY_MAX_RUN_USD')
        if cap:
            value=float(cap)
            if not math.isfinite(value) or value<=0:
                raise ValueError('Positive finite APIFY_MAX_RUN_USD required')
            params['maxTotalChargeUsd']=value
        elif os.getenv('DEPLOYMENT_MODE')=='live':
            raise ValueError('Set an explicit per-run cost cap before live dispatch')
        response = self.client.post(f'actor-tasks/{task_id}/runs',json=overrides,
                                    params=params)
        response.raise_for_status()
        return response.json()['data']

    def wait(self, run_id, deadline_seconds=1900):
        deadline = time.monotonic()+deadline_seconds
        while time.monotonic()<deadline:
            run = self.get(f'actor-runs/{run_id}')['data']
            if run['status'] in {'SUCCEEDED','FAILED','ABORTED','TIMED-OUT'}:
                if run['status'] != 'SUCCEEDED':
                    raise ActorRunFailed('actor_'+run['status'])
                return run
            time.sleep(10)
        raise TimeoutError('poll_deadline_resume_same_run')

    def items(self, dataset_id, page_size=250):
        offset = 0
        while True:
            batch = self.get(f'datasets/{dataset_id}/items',
                             {'offset':offset,'limit':page_size,'format':'json','clean':'true'})
            if not batch:
                return
            yield from batch
            offset += len(batch)


def adapt(row, mapping, kind='post', parent=None):
    # Explicit flat-key mapping; no silent guessing across actor schema changes.
    result = {target:row[field] for target,field in mapping.items() if field in row}
    result['kind'] = kind
    if parent:
        result.update(parent_external_id=parent,parent_kind='post')
    if 'external_id' in result:
        result['external_id'] = str(result['external_id'])
    return result
