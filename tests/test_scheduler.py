import asyncio
import time

import pytest
from app.services.llm_client import LLMResponse
from app.services.session_cache import FakeSessionCache  # noqa: F401  ensure import path works


def test_only_one_pending_task_per_phone(client):
    """When two messages arrive close together, only one scheduled task is active."""
    app = client.app
    # app.state.pending_tasks should exist
    assert hasattr(app.state, 'pending_tasks')

    payload = lambda text: {
        'event': 'messages.upsert',
        'instance': 'nyo-agent',
        'data': {
            'key': {'remoteJid': '573001234567@s.whatsapp.net', 'fromMe': False},
            'message': {'conversation': text},
            'messageTimestamp': 1721400000,
        },
    }
    headers = {'X-Evolution-Token': 'test-token'}

    # Send 3 messages in rapid succession
    client.post('/api/v1/whatsapp/inbox', json=payload('Hola'), headers=headers)
    client.post('/api/v1/whatsapp/inbox', json=payload('tengo'), headers=headers)
    client.post('/api/v1/whatsapp/inbox', json=payload('pregunta'), headers=headers)

    pending = app.state.pending_tasks
    assert '573001234567' in pending
    task = pending['573001234567']
    assert isinstance(task, asyncio.Task)
    assert not task.done()


def test_buffer_concatenated_in_single_flush(client):
    """All buffered messages are concatenated and processed exactly once."""
    app = client.app
    sent_texts = []

    # Patch the whatsapp client to record sends
    original_send = app.state.whatsapp_client.send_text

    async def record_send(phone, text):
        sent_texts.append((phone, text))
        return True

    app.state.whatsapp_client.send_text = record_send

    payload = lambda text: {
        'event': 'messages.upsert',
        'instance': 'nyo-agent',
        'data': {
            'key': {'remoteJid': '573001234567@s.whatsapp.net', 'fromMe': False},
            'message': {'conversation': text},
            'messageTimestamp': 1721400000,
        },
    }
    headers = {'X-Evolution-Token': 'test-token'}

    # Queue an LLM response before the burst so the workflow has something to return
    app.state.llm.queue_response(LLMResponse(text='Respuesta única'))

    client.post('/api/v1/whatsapp/inbox', json=payload('Hola'), headers=headers)
    client.post('/api/v1/whatsapp/inbox', json=payload('tengo'), headers=headers)
    client.post('/api/v1/whatsapp/inbox', json=payload('pregunta'), headers=headers)

    # wait for debounce_seconds(0)+1 sleep + typing delay (min 0.8s)
    time.sleep(2.5)

    # Only one reply should have been sent
    assert len(sent_texts) == 1
    phone, text = sent_texts[0]
    assert phone == '573001234567'
    assert text == 'Respuesta única'

    # restore to avoid cross-test bleed (defensive)
    app.state.whatsapp_client.send_text = original_send
