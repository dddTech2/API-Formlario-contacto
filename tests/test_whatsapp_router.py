import pytest


def webhook_payload(phone='573001234567', text='Hola', from_me=False):
    return {
        'event': 'messages.upsert',
        'instance': 'nyo-agent',
        'data': {
            'key': {'remoteJid': f'{phone}@s.whatsapp.net', 'fromMe': from_me},
            'message': {'conversation': text},
            'messageTimestamp': 1721400000,
        },
    }


def test_inbox_rejects_invalid_token(client):
    resp = client.post(
        '/api/v1/whatsapp/inbox',
        json=webhook_payload(),
        headers={'X-Evolution-Token': 'wrong'},
    )
    assert resp.status_code == 401


def test_inbox_sandbox_rejects_unknown_phone(client):
    resp = client.post(
        '/api/v1/whatsapp/inbox',
        json=webhook_payload(phone='999999999999'),
        headers={'X-Evolution-Token': 'test-token'},
    )
    assert resp.status_code == 200
    assert resp.json() == {'status': 'ignored'}


def test_inbox_sandbox_accepts_known_phone_and_queues(client):
    resp = client.post(
        '/api/v1/whatsapp/inbox',
        json=webhook_payload(phone='573001234567', text='Hola'),
        headers={'X-Evolution-Token': 'test-token'},
    )
    assert resp.status_code == 200
    assert resp.json() == {'status': 'queued'}


def test_inbox_ignores_from_me_messages(client):
    resp = client.post(
        '/api/v1/whatsapp/inbox',
        json=webhook_payload(from_me=True),
        headers={'X-Evolution-Token': 'test-token'},
    )
    assert resp.status_code == 200
    assert resp.json() == {'status': 'ignored'}


def test_health_endpoint_reports_dependencies(client):
    resp = client.get('/api/v1/whatsapp/health')
    assert resp.status_code == 200
    body = resp.json()
    assert 'evolution_api' in body
    assert 'redis' in body
    assert 'gemini' in body
    assert body['status'] in ('ok', 'degraded')


def test_end_to_end_webhook_sends_whatsapp_reply(client):
    """Full flow: POST /inbox -> debounce -> workflow -> Evolution.send_text."""
    from app.services.llm_client import LLMResponse
    app = client.app

    sent = []
    original = app.state.whatsapp_client.send_text

    async def record(phone, text):
        sent.append((phone, text))
        return True

    app.state.whatsapp_client.send_text = record

    # Queue the LLM response the workflow will return
    app.state.llm.queue_response(LLMResponse(text='¡Hola! ¿En qué te ayudo?'))

    payload = {
        'event': 'messages.upsert',
        'instance': 'nyo-agent',
        'data': {
            'key': {'remoteJid': '573001234567@s.whatsapp.net', 'fromMe': False},
            'message': {'conversation': 'Hola'},
            'messageTimestamp': 1721400000,
        },
    }
    resp = client.post('/api/v1/whatsapp/inbox', json=payload, headers={'X-Evolution-Token': 'test-token'})
    assert resp.status_code == 200
    assert resp.json() == {'status': 'queued'}

    # Wait for the background task (DEBOUNCE_SECONDS=0 -> sleep 1s + typing delay)
    import time
    time.sleep(2.5)

    # The reply must have been sent via Evolution client
    assert len(sent) == 1
    phone, text = sent[0]
    assert phone == '573001234567'
    assert text == '¡Hola! ¿En qué te ayudo?'


def test_end_to_end_marks_read_and_typing_before_reply(client):
    """Debounced flow must mark chat as read and emit typing before send_text."""
    from app.services.llm_client import LLMResponse
    app = client.app

    sent = []
    reads = []
    typings = []

    async def record_text(phone, text):
        sent.append((phone, text))
        return True

    async def record_read(phone, message_ids=None):
        reads.append((phone, message_ids or []))
        return True

    async def record_typing(phone, delay_ms):
        typings.append((phone, delay_ms))
        return True

    app.state.whatsapp_client.send_text = record_text
    app.state.whatsapp_client.mark_as_read = record_read
    app.state.whatsapp_client.send_typing = record_typing

    # Medium reply so delay_ms = max(80*30, 800) = 2400ms, well below the 5s clamp.
    medium_reply = 'Respuesta corta de prueba ' * 3  # ~78 chars
    app.state.llm.queue_response(LLMResponse(text=medium_reply))

    payload = {
        'event': 'messages.upsert',
        'instance': 'nyo-agent',
        'data': {
            'key': {'remoteJid': '573001234567@s.whatsapp.net', 'fromMe': False},
            'message': {'conversation': 'Hola'},
            'messageTimestamp': 1721400000,
        },
    }
    resp = client.post('/api/v1/whatsapp/inbox', json=payload, headers={'X-Evolution-Token': 'test-token'})
    assert resp.status_code == 200

    import time
    # 1s debounce + ~2.4s typing + slack
    time.sleep(4)

    assert reads and reads[0][0] == '573001234567', 'expected mark_as_read on processed phone'
    assert len(typings) == 1
    assert typings[0][0] == '573001234567'
    # delay_ms should be proportional to len(medium_reply) and clamped to [800, 5000]
    assert 800 <= typings[0][1] <= 5000
    assert len(sent) == 1
    assert sent[0][0] == '573001234567'
