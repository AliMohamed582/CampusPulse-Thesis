"""Auditable baselines, NOT validated sentiment, NER or enrollment predictions."""
import hashlib
import math
import os
import re
import unicodedata
from functools import lru_cache

ETL_VERSION = 'baseline-1'
TOPICS = {
    'tuition': ['tuition', 'fees', 'مصروفات', 'مصاريف'],
    'scholarships': ['scholarship', 'منحة', 'منح'],
    'campus_life': ['campus', 'club', 'حياة جامعية', 'انشطة'],
    'satisfaction': ['satisfied', 'disappointed', 'راضي', 'ندمان'],
    'careers': ['career', 'internship', 'وظيفة', 'تدريب'],
    'faculty': ['professor', 'faculty', 'دكتور', 'تدريس'],
    'facilities': ['lab', 'library', 'معمل', 'مكتبة'],
    'administration': ['administration', 'admission', 'ادارة', 'قبول'],
    'exchange': ['exchange', 'تبادل'],
    'recognition': ['accreditation', 'recognition', 'اعتماد', 'اعتراف'],
}


def redact(text):
    text = re.sub(r'https?://\S+|www\.\S+', '[URL]', text)
    text = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[EMAIL]', text)
    text = re.sub(r'(?<!\w)\+?\d[\d\s().-]{6,}\d(?!\w)', '[PHONE]', text)
    return re.sub(r'(?<!\w)@[\w.]+', '[HANDLE]', text)


def normalize(text):
    text = unicodedata.normalize('NFKC', text).lower()
    text = re.sub('[\u064b-\u065f\u0670\u0640]', '', text)
    text = text.translate(str.maketrans('أإآى', 'اااي'))
    return ' '.join(text.split())  # Preserve negation, emoji and dialect.


def language(text):
    ar = bool(re.search('[\u0621-\u064a]', text))
    en = bool(re.search('[A-Za-z]', text))
    return 'mixed' if ar and en else 'ar' if ar else 'en' if en else 'und'


def topics(text):
    text = normalize(text)
    result=[]
    for topic,terms in TOPICS.items():
        for term in terms:
            prefix=r'(?:ال)?' if re.search('[\u0621-\u064a]',term) else ''
            match=re.search(r'(?<!\w)'+prefix+re.escape(normalize(term))+r'(?!\w)',text)
            if match:
                result.append({'topic':topic,'evidence':match.group(0),'method':'keyword-baseline'})
    return result


def split_text(text, size=160, overlap=30):
    if size <= overlap or overlap < 0:
        raise ValueError('invalid chunk window')
    words = text.split()
    result = []
    for start in range(0, len(words), size-overlap):
        result.append(' '.join(words[start:start+size]))
        if start+size >= len(words):
            break
    return result


def model_id():
    mode = os.getenv('EMBEDDING_MODE', 'hash-demo')
    if mode == 'bge-m3-gguf':
        from app.bge_gguf import MODEL_ID
        if not os.getenv('BGE_GGUF_PATH'):
            raise ValueError('BGE_GGUF_PATH required for pinned quantized encoder')
        return MODEL_ID
    if mode == 'hash-demo':
        return 'hash-demo-v1-1024'
    if mode != 'bge-m3' or not os.getenv('MODEL_REVISION'):
        raise ValueError('bge-m3 needs a pinned MODEL_REVISION; unknown modes forbidden')
    return 'BAAI/bge-m3@' + os.environ['MODEL_REVISION']


@lru_cache(maxsize=1)
def encoder():
    if os.getenv('EMBEDDING_MODE') == 'bge-m3-gguf':
        from app.bge_gguf import encoder as gguf_encoder
        return gguf_encoder(os.environ['BGE_GGUF_PATH'])
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer('BAAI/bge-m3', revision=os.environ['MODEL_REVISION'],
        local_files_only=os.getenv('MODEL_LOCAL_ONLY') == 'true')


def embed_many(texts):
    if not texts:
        return []
    if model_id().startswith(('BAAI/','gpustack/')):
        vectors = encoder().encode(texts, batch_size=int(os.getenv('EMBEDDING_BATCH_SIZE', '8')),
                                   normalize_embeddings=True).tolist()
        for vector in vectors:
            vector_literal(vector)
            if not any(vector):
                raise ValueError('Zero semantic vector')
        return vectors
    return [embed(text) for text in texts]


def embed(text):
    if model_id().startswith(('BAAI/','gpustack/')):
        return encoder().encode(text, normalize_embeddings=True).tolist()
    # Stable offline test vector; no semantic/cross-language capability claimed.
    vector = [0.0] * 1024
    for token in re.findall(r'\w+', normalize(text)):
        h = hashlib.sha256(token.encode()).digest()
        vector[int.from_bytes(h[:4], 'big') % 1024] += 1 if h[4] % 2 else -1
    norm = math.sqrt(sum(x*x for x in vector))
    return [x/norm for x in vector] if norm else vector


def vector_literal(vector):
    if len(vector) != 1024 or not all(math.isfinite(x) for x in vector):
        raise ValueError('invalid embedding')
    return '[' + ','.join(str(float(x)) for x in vector) + ']'
