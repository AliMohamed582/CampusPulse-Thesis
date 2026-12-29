"""Loopback HTTP client shared by Streamlit and the integration smoke test."""
import hashlib
import json
import os
from datetime import date, datetime, time, timedelta
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from urllib.parse import urlparse


def file_sha256(path: str) -> str:
    digest=hashlib.sha256()
    with open(path,"rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            digest.update(block)
    return digest.hexdigest()


def build_snapshot_payload(
    question: str,
    sources: list[str],
    start_date: date,
    end_date: date,
    snapshot_sha256: str,
    retrieval: str,
    generate: bool,
) -> dict[str, object]:
    if not question.strip():
        raise ValueError("Enter a question in Arabic or English.")
    if not sources:
        raise ValueError("Select at least one Facebook source.")
    if start_date>end_date:
        raise ValueError("The start date must not be after the end date.")
    if retrieval not in {"lexical","hybrid"}:
        raise ValueError("Select lexical or hybrid retrieval.")
    if len(snapshot_sha256)!=64 or any(c not in "0123456789abcdef" for c in snapshot_sha256):
        raise ValueError("The dataset checksum is invalid.")
    after=datetime.combine(start_date,time.min).isoformat()
    before=datetime.combine(end_date+timedelta(days=1),time.min).isoformat()
    return dict(question=question.strip(),sources=list(sources),after=after,before=before,
                snapshot_sha256=snapshot_sha256,retrieval=retrieval,generate=bool(generate))


def ask_snapshot(payload, endpoint=None):
    endpoint=endpoint or os.getenv("CAMPUSPULSE_RAG_URL","http://127.0.0.1:8765/ask")
    u=urlparse(endpoint)
    if u.scheme!='http' or u.hostname not in {'localhost','127.0.0.1','::1'} or u.username or u.password:
        raise ValueError("Evidence service must use a trusted local loopback URL.")
    req=Request(endpoint,data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json'},method='POST')
    try:
        with urlopen(req,timeout=150) as response:
            try:
                result=json.load(response)
            except (ValueError,UnicodeDecodeError):
                raise RuntimeError("Evidence service returned an invalid response.") from None
            if not isinstance(result,dict):
                raise RuntimeError("Evidence service returned an invalid response.")
            return result
    except HTTPError as e:
        raise RuntimeError(f"Evidence request rejected (HTTP {e.code}). Check snapshot and filters.") from None
    except (URLError,TimeoutError):
        raise RuntimeError("Evidence service unavailable. Start the local backend and retry.") from None
