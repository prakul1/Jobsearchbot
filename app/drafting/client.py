from functools import lru_cache

from openai import OpenAI

from app.config import settings

# The OpenAI SDK has its own built-in exponential backoff (including
# Retry-After handling) controlled via max_retries, so outbound calls don't
# need a second retry layer wrapped around them.
OPENAI_MAX_RETRIES = 5


@lru_cache
def get_openai_client() -> OpenAI:
    return OpenAI(api_key=settings.openai_api_key, max_retries=OPENAI_MAX_RETRIES)
