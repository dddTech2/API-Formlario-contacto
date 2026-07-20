import asyncio
import pytest
from app.services.session_cache import FakeSessionCache


def test_buffer_appends_until_flush():
    cache = FakeSessionCache()
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(cache.append_message('571', 'Hola'))
        loop.run_until_complete(cache.append_message('571', 'tengo una pregunta'))
        buf = loop.run_until_complete(cache.flush_buffer('571'))
    finally:
        loop.close()
    assert buf == ['Hola', 'tengo una pregunta']


def test_debounce_key_set_and_clears():
    cache = FakeSessionCache()
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(cache.mark_debounced('571', ttl=8))
        assert loop.run_until_complete(cache.is_debounced('571')) is True
        loop.run_until_complete(cache.clear_debounce('571'))
        assert loop.run_until_complete(cache.is_debounced('571')) is False
    finally:
        loop.close()


def test_state_save_and_load():
    cache = FakeSessionCache()
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(cache.save_state('571', {'node': 'qualifying'}))
        state = loop.run_until_complete(cache.load_state('571'))
    finally:
        loop.close()
    assert state == {'node': 'qualifying'}
