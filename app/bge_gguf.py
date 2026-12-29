"""Offline, checksum-pinned BGE-M3 GGUF encoder; no network clients."""
import hashlib, os, threading
from functools import lru_cache
from pathlib import Path
import numpy as np
MODEL_ID="gpustack/bge-m3-GGUF@2d48f1737679ad900d5c26c5aad5410e9c70fdca:Q4_K_M:cls-l2-512"
SHA256="6d39681b26c61279ac1f82db35a04a05009e94c415b51c858ff571489a82fc06"
class BGEGGUF:
    def __init__(self,path):
        from llama_cpp import Llama, LLAMA_POOLING_TYPE_CLS
        with Path(path).open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=SHA256:
                raise ValueError("Embedding model checksum mismatch")
        self.model=Llama(model_path=str(path),embedding=True,n_ctx=512,n_batch=512,n_ubatch=512,n_threads=min(6,os.cpu_count() or 1),n_gpu_layers=0,pooling_type=LLAMA_POOLING_TYPE_CLS,verbose=False)
        self.lock=threading.Lock()
    def encode(self,texts,*,batch_size=32,normalize_embeddings=True):
        one=isinstance(texts,str)
        if one: texts=[texts]
        out=[]
        with self.lock:
            for j in range(0,len(texts),batch_size):
                v=np.asarray(self.model.embed(texts[j:j+batch_size],normalize=normalize_embeddings,truncate=True),dtype=np.float32)
                if v.shape!=(len(texts[j:j+batch_size]),1024) or not np.isfinite(v).all():
                    raise ValueError("Unexpected embedding shape")
                out.extend(v)
        a=np.asarray(out,dtype=np.float32)
        return a[0] if one else a
@lru_cache(maxsize=1)
def encoder(path):
    return BGEGGUF(path)
