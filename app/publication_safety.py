"""Publication-safe text handling shared by the snapshot API and dashboard."""
import re

import core
from app.nlp import redact as redact_backend


def safe_text(text: object) -> str:
    text = redact_backend(core.redact(str(text)))
    return re.sub(r'(?<!\w)@[\w.]+|https?://\S+|www\.\S+|[\w.+-]+@[\w.-]+\.[\w.]+', '[redacted]', text)
