"""Environment compatibility without logging secrets."""
import os
import re
from pathlib import Path


def apify_token():
    canonical = os.getenv('APIFY_API_TOKEN', '')
    legacy = os.getenv('APIFY_TOKEN', '')
    if canonical and legacy and canonical != legacy:
        raise ValueError('Conflicting Apify credential variables')
    token = canonical or legacy
    if not token:
        raise ValueError('APIFY_API_TOKEN required')
    return token


def sources_path():
    return Path(os.getenv('SOURCES_CONFIG', 'config/sources.json'))


def validate_live():
    if os.getenv('EMBEDDING_MODE') != 'bge-m3':
        raise ValueError('Live deployment requires semantic embeddings')
    if not re.fullmatch(r'[0-9a-f]{40}', os.getenv('MODEL_REVISION', '')):
        raise ValueError('MODEL_REVISION must be a full model commit SHA')
    for key in ('API_KEY', 'ADMIN_KEY'):
        if len(os.getenv(key, '')) < 32 or 'change' in os.getenv(key, '').lower():
            raise ValueError(f'{key} needs a unique random secret of at least 32 characters')
    if os.environ['API_KEY'] == os.environ['ADMIN_KEY']:
        raise ValueError('Use different researcher and administrator keys')

