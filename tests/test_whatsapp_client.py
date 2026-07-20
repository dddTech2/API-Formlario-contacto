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


def test_mark_as_read_calls_chat_endpoint(monkeypatch):
    calls = []

    async def fake_post(self, url, json=None, headers=None, **kwargs):
        calls.append({'url': url, 'json': json, 'headers': headers})
        return httpx.Response(200, json={'ok': True})

    monkeypatch.setattr(httpx.AsyncClient, 'post', fake_post)

    client = EvolutionClient(base_url='https://e.x', api_key='k', instance='nyo-agent')
    result = asyncio.new_event_loop().run_until_complete(
        client.mark_as_read('573001234567', message_ids=['MSG-1'])
    )

    assert result is True
    assert calls[0]['url'].endswith('/chat/markMessageAsRead/nyo-agent')
    assert calls[0]['json']['readMessages'] == [
        {'remoteJid': '573001234567@s.whatsapp.net', 'fromMe': False, 'id': 'MSG-1'}
    ]
    assert calls[0]['headers']['apikey'] == 'k'


def test_mark_as_read_skips_when_no_ids():
    fake = FakeEvolutionClient()
    loop = asyncio.new_event_loop()
    try:
        ok = loop.run_until_complete(fake.mark_as_read('573001234567'))
    finally:
        loop.close()
    # base Fake doesn't implement the skip; but EvolutionClient does.
    client = EvolutionClient(base_url='https://e.x', api_key='k', instance='nyo-agent')
    loop = asyncio.new_event_loop()
    try:
        ok = loop.run_until_complete(client.mark_as_read('573001234567'))
    finally:
        loop.close()
    assert ok is False


def test_send_typing_calls_presence_endpoint(monkeypatch):
    calls = []

    async def fake_post(self, url, json=None, headers=None, **kwargs):
        calls.append({'url': url, 'json': json, 'headers': headers})
        return httpx.Response(200, json={'ok': True})

    monkeypatch.setattr(httpx.AsyncClient, 'post', fake_post)

    client = EvolutionClient(base_url='https://e.x', api_key='k', instance='nyo-agent')
    result = asyncio.new_event_loop().run_until_complete(client.send_typing('573001234567', 2000))

    assert result is True
    assert calls[0]['url'].endswith('/chat/sendPresence/nyo-agent')
    assert calls[0]['json']['presence'] == 'composing'
    assert calls[0]['json']['delay'] == 2000
    assert calls[0]['json']['number'] == '573001234567'


def test_fake_client_records_read_and_typing():
    fake = FakeEvolutionClient()
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(fake.mark_as_read('571', message_ids=['M1']))
        loop.run_until_complete(fake.send_typing('571', 1500))
    finally:
        loop.close()
    assert fake.read_marks == [('571', ['M1'])]
    assert fake.typing == [('571', 1500)]
