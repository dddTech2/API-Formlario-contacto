import time


def test_metrics_starts_at_zero(client):
    resp = client.get('/api/v1/whatsapp/metrics')
    assert resp.status_code == 200
    body = resp.json()
    assert body['messages_received_total'] == 0
    assert body['qualified_leads_total'] == 0
    assert body['handoffs_total'] == 0
    assert body['llm_errors_total'] == 0


def test_metrics_increments_on_received_message(client):
    # Send a webhook (queued, background task fires with empty FakeLLM → error)
    payload = {
        'event': 'messages.upsert',
        'instance': 'nyo-agent',
        'data': {
            'key': {'remoteJid': '573001234567@s.whatsapp.net', 'fromMe': False},
            'message': {'conversation': 'Hola'},
            'messageTimestamp': 1721400000,
        },
    }
    client.post(
        '/api/v1/whatsapp/inbox',
        json=payload,
        headers={'X-Evolution-Token': 'test-token'},
    )
    # Background task sleeps debounce_seconds+1 = 1s. Wait 1.5s for it to run.
    time.sleep(1.5)
    body = client.get('/api/v1/whatsapp/metrics').json()
    assert body['messages_received_total'] >= 1
    # Background task with empty FakeLLM raises LLMError → llm_errors_total increments
    assert body['llm_errors_total'] >= 1
