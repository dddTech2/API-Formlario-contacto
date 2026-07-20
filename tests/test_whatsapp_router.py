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

    # Wait for the background task (DEBOUNCE_SECONDS=0 -> sleep 1s)
    import time
    time.sleep(1.5)

    # The reply must have been sent via Evolution client
    assert len(sent) == 1
    phone, text = sent[0]
    assert phone == '573001234567'
    assert text == '¡Hola! ¿En qué te ayudo?'
