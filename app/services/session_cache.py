from __future__ import annotations

import json
from typing import Any


class SessionCache:
    """Async Redis-backed debounce buffer + per-phone state."""

    def __init__(self, redis_url: str, debounce_seconds: int = 8, ttl_hours: int = 24) -> None:
        import redis.asyncio as aioredis
        self.redis = aioredis.from_url(redis_url, decode_responses=True)
        self.debounce_seconds = debounce_seconds
        self.ttl_seconds = ttl_hours * 3600

    async def append_message(self, phone: str, content: str) -> None:
        key = f'buffer:{phone}'
        await self.redis.rpush(key, content)
        await self.redis.expire(key, self.debounce_seconds * 10)

    async def flush_buffer(self, phone: str) -> list[str]:
        key = f'buffer:{phone}'
        items = await self.redis.lrange(key, 0, -1)
        await self.redis.delete(key)
        return list(items)

    async def mark_debounced(self, phone: str, ttl: int | None = None) -> None:
        await self.redis.setex(f'debounced:{phone}', ttl or self.debounce_seconds, '1')

    async def is_debounced(self, phone: str) -> bool:
        return bool(await self.redis.exists(f'debounced:{phone}'))

    async def clear_debounce(self, phone: str) -> None:
        await self.redis.delete(f'debounced:{phone}')

    async def save_state(self, phone: str, state: dict[str, Any]) -> None:
        await self.redis.setex(
            f'state:{phone}', self.ttl_seconds, json.dumps(state),
        )

    async def load_state(self, phone: str) -> dict[str, Any] | None:
        raw = await self.redis.get(f'state:{phone}')
        if raw is None:
            return None
        return json.loads(raw)


class FakeSessionCache:
    """In-memory drop-in replacement for tests. Does NOT inherit from SessionCache
    to avoid the Redis connection in __init__."""

    def __init__(self) -> None:
        self._buffer: dict[str, list[str]] = {}
        self._debounced: dict[str, bool] = {}
        self._state: dict[str, dict] = {}

    async def append_message(self, phone: str, content: str) -> None:
        self._buffer.setdefault(phone, []).append(content)

    async def flush_buffer(self, phone: str) -> list[str]:
        return self._buffer.pop(phone, [])

    async def mark_debounced(self, phone: str, ttl: int | None = None) -> None:
        self._debounced[phone] = True

    async def is_debounced(self, phone: str) -> bool:
        return self._debounced.get(phone, False)

    async def clear_debounce(self, phone: str) -> None:
        self._debounced.pop(phone, None)

    async def save_state(self, phone: str, state: dict) -> None:
        self._state[phone] = state

    async def load_state(self, phone: str) -> dict | None:
        return self._state.get(phone)
