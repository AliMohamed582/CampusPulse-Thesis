"""Build a private, optional BGE-M3 GGUF index of the exact dashboard snapshot.
Do not commit the vectors; they are derived from private research records.
"""
import argparse
import hashlib
from pathlib import Path
import os,time
import numpy as np
from app.bge_gguf import MODEL_ID,encoder
from app.snapshot_api import corpus

def build(output):
    digest,(_,p,_,_)=corpus()
    enc=encoder(os.environ['BGE_GGUF_PATH'])
    texts=p.text.tolist()
    ids=sorted(range(len(texts)),key=lambda i:len(texts[i]))
    vec=np.zeros((len(texts),1024),dtype=np.float32)
    step=32
    t=time.monotonic()
    for j in range(0,len(ids),step):
        block=ids[j:j+step]
        v=enc.encode([texts[i] for i in block],batch_size=step)
        vec[block]=v
        if (j//step)%10==0 or j+step>=len(ids):
            done=min(j+step,len(ids))
            print(f"Indexed {done}/{len(ids)} passages, {time.monotonic()-t:.1f}s",flush=True)
    if not np.isfinite(vec).all() or not np.allclose(np.linalg.norm(vec,axis=1),1,atol=1e-3):
        raise ValueError('Index contains non-normalized or invalid vectors')
    output=Path(output); temp=output.with_suffix(output.suffix+'.tmp')
    with temp.open('wb') as f:
        np.savez_compressed(f,embeddings=vec,snapshot_sha256=np.asarray(digest),model_id=np.asarray(MODEL_ID))
    temp.replace(output)
    print("Completed full snapshot:",vec.shape,MODEL_ID,flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--output',default='private_semantic_index.npz')
    build(ap.parse_args().output)
