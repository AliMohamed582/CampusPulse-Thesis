"""Loopback HTTP client shared by Streamlit and the integration smoke test."""
import json, os
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from urllib.parse import urlparse

def ask_snapshot(payload, endpoint=None):
    endpoint=endpoint or os.getenv("CAMPUSPULSE_RAG_URL","http://127.0.0.1:8765/ask")
    u=urlparse(endpoint)
    if u.scheme!='http' or u.hostname not in {'localhost','127.0.0.1','::1'} or u.username or u.password:
        raise ValueError("Evidence service must use a trusted local loopback URL.")
    req=Request(endpoint,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
    try:
        with urlopen(req,timeout=150) as response: return json.load(response)
    except HTTPError as e:
        raise RuntimeError(f"Evidence request rejected (HTTP {e.code}). Check snapshot and filters.") from None
    except (URLError,TimeoutError):
        raise RuntimeError("Evidence service unavailable. Start the local backend and retry.") from None
