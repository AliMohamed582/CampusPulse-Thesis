"""Explicit download step; subsequent services can run with local files only."""
import os
from app.settings import validate_live
from app.nlp import encoder, vector_literal


if __name__ == '__main__':
    validate_live()
    os.environ['MODEL_LOCAL_ONLY'] = 'false'
    model = encoder()
    for text in ('University tuition and scholarships', 'المصروفات والمنح الدراسية'):
        vector_literal(model.encode(text, normalize_embeddings=True).tolist())
    print('Pinned model loaded; English and Arabic vectors have 1024 finite dimensions.')
