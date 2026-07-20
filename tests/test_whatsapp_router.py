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
