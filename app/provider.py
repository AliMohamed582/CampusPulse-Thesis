"""Optional external generation. Local cited extraction remains the default."""
import os


def generator_for(source):
    mode = os.getenv('RAG_GENERATION_MODE', 'extractive')
    if mode == 'extractive':
        return None, None
    if mode != 'openai':
        raise ValueError('Unknown RAG_GENERATION_MODE')
    allowed = {s.strip() for s in os.getenv('EXTERNAL_LLM_APPROVED_SOURCES', '').split(',') if s.strip()}
    if not source or source not in allowed:
        raise ValueError('Select an explicitly approved source for external processing')
    if not os.getenv('OPENAI_API_KEY') or not os.getenv('OPENAI_CHAT_MODEL'):
        raise ValueError('OpenAI key and explicit account-supported model required')
    from langchain_openai import ChatOpenAI
    model = ChatOpenAI(model=os.environ['OPENAI_CHAT_MODEL'], timeout=45, max_retries=2,
                      max_tokens=1500, model_kwargs={'store': False})
    return model, os.environ['OPENAI_CHAT_MODEL']
