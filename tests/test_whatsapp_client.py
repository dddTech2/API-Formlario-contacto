import asyncio
import httpx
import pytest
from app.services.whatsapp_client import EvolutionClient, FakeEvolutionClient


def test_send_text_calls_evolution_endpoint(monkeypatch):
    calls = []

    async def fake_post(self, url, json=None, headers=None, **kwargs):
        calls.append({'url': url, 'json': json, 'headers': headers})
        return httpx.Response(200, json={'ok': True})

    monkeypatch.setattr(httpx.AsyncClient, 'post', fake_post)

    client = EvolutionClient(
        base_url='https://evolution.example.com',
        api_key='k',
        instance='nyo-agent',
    )
    result = asyncio.new_event_loop().run_until_complete(
        client.send_text('573001234567', 'Hola'),
    )

    assert result is True
    assert calls[0]['json']['number'] == '573001234567'
    assert calls[0]['json']['text'] == 'Hola'
    assert 'nyo-agent' in calls[0]['url']
    assert calls[0]['headers']['apikey'] == 'k'


def test_fake_client_records_sends():
    fake = FakeEvolutionClient()
    asyncio.new_event_loop().run_until_complete(fake.send_text('571', 'msg'))
    assert fake.sent == [('571', 'msg')]
