import asyncio
import pytest
from app.services.session_cache import FakeSessionCache


def test_debounce_buffers_rapid_messages():
    cache = FakeSessionCache()
    loop = asyncio.new_event_loop()
    try:
        async def scenario():
            await cache.append_message('571', 'Hola')
            await cache.mark_debounced('571', ttl=8)
            # Three more messages within the window
            await cache.append_message('571', 'tengo')
            await cache.append_message('571', 'una')
            await cache.append_message('571', 'pregunta')
            await cache.mark_debounced('571', ttl=8)
            # After window: caller clears debounce and flushes
            await cache.clear_debounce('571')
            return await cache.flush_buffer('571')
        buf = loop.run_until_complete(scenario())
    finally:
        loop.close()
    assert len(buf) == 4
    assert ' '.join(buf) == 'Hola tengo una pregunta'
