import hashlib
import json
import logging
from functools import lru_cache

from django.conf import settings
from redis import Redis
from redis.exceptions import RedisError


logger = logging.getLogger(__name__)
TTL_SECONDS = 24 * 60 * 60


@lru_cache(maxsize=1)
def redis_client(url):
    if not url.startswith("rediss://"):
        raise ValueError("REDIS_URL must use TLS (rediss://).")
    return Redis.from_url(url, decode_responses=True, socket_timeout=3,
                          socket_connect_timeout=3, ssl_check_hostname=True)


def cached_answer(question, k, compute):
    if not settings.REDIS_URL:
        return {**compute(question, k), "cache_hit": False}

    normalized = " ".join(question.lower().split())
    identity = [normalized, k, settings.LLM_BASE_URL, settings.LLM_MODEL,
                settings.EMBEDDING_MODEL, settings.RAG_MAX_DIST,
                settings.QDRANT_URL, settings.DATABASES["default"]["HOST"],
                settings.DATABASES["default"]["NAME"]]
    digest = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    key = f"{settings.RAG_CACHE_NAMESPACE}:{digest}"
    client = redis_client(settings.REDIS_URL)
    try:
        value = client.get(key)
        if value is not None:
            return {**json.loads(value), "cache_hit": True, "llm_called": False, "usage": {}}
    except (RedisError, json.JSONDecodeError):
        logger.warning("RAG cache read failed")

    result = compute(question, k)
    if result["grounded"]:
        try:
            client.set(key, json.dumps(result, ensure_ascii=False), ex=TTL_SECONDS)
        except RedisError:
            logger.warning("RAG cache write failed")
    return {**result, "cache_hit": False}
