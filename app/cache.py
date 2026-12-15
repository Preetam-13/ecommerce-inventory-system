"""Product cache. Redis when REDIS_URL is set; otherwise caching is simply off.

Cache errors never break a request: on any Redis failure we fall back to the database.
"""

import json
import logging
import time
from typing import Protocol

import redis

from app.config import settings

log = logging.getLogger(__name__)


class Cache(Protocol):
    def get(self, key: str) -> dict | None: ...
    def set(self, key: str, value: dict, ttl_seconds: int) -> None: ...
    def delete(self, *keys: str) -> None: ...


class NullCache:
    def get(self, key):
        return None

    def set(self, key, value, ttl_seconds):
        pass

    def delete(self, *keys):
        pass


class RedisCache:
    def __init__(self, url: str):
        self.client = redis.Redis.from_url(url, decode_responses=True, socket_timeout=0.5)

    def get(self, key):
        try:
            raw = self.client.get(key)
            return json.loads(raw) if raw else None
        except redis.RedisError:
            log.warning("Redis get failed for %s; using the database", key)
            return None

    def set(self, key, value, ttl_seconds):
        try:
            self.client.set(key, json.dumps(value), ex=ttl_seconds)
        except redis.RedisError:
            log.warning("Redis set failed for %s", key)

    def delete(self, *keys):
        if not keys:
            return
        try:
            self.client.delete(*keys)
        except redis.RedisError:
            log.warning("Redis delete failed for %s", keys)


class InMemoryCache:
    """Used in tests in place of Redis."""

    def __init__(self):
        self.store: dict[str, tuple[float, dict]] = {}

    def get(self, key):
        entry = self.store.get(key)
        if entry is None or entry[0] < time.monotonic():
            return None
        return entry[1]

    def set(self, key, value, ttl_seconds):
        self.store[key] = (time.monotonic() + ttl_seconds, value)

    def delete(self, *keys):
        for key in keys:
            self.store.pop(key, None)


def product_key(product_id: int) -> str:
    return f"product:{product_id}"


_cache: Cache = RedisCache(settings.redis_url) if settings.redis_url else NullCache()


def get_cache() -> Cache:
    return _cache
