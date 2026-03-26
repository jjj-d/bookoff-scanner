import time
from typing import Optional, Any


class TimedCache:
    def __init__(self):
        self._store: dict[str, tuple[Any, float]] = {}

    def get(self, key: str) -> Optional[Any]:
        if key not in self._store:
            return None
        value, expires_at = self._store[key]
        if time.time() > expires_at:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        self._store[key] = (value, time.time() + ttl_seconds)

    def delete(self, key: str) -> None:
        self._store.pop(key, None)


# Shared cache instances
token_cache = TimedCache()    # eBay OAuth token (TTL: 7200s)
fx_cache = TimedCache()       # USD/JPY rate (TTL: 3600s)
