from __future__ import annotations

import httpx


class EvolutionClient:
    """Async wrapper around Evolution API's /message/sendText/<instance> endpoint."""

    def __init__(self, base_url: str, api_key: str, instance: str) -> None:
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.instance = instance

    async def send_text(self, phone: str, text: str) -> bool:
        url = f'{self.base_url}/message/sendText/{self.instance}'
        headers = {'apikey': self.api_key, 'Content-Type': 'application/json'}
        payload = {'number': phone, 'text': text, 'options': {'delay': 200}}
        async with httpx.AsyncClient(timeout=15) as http:
            try:
                resp = await http.post(url, json=payload, headers=headers)
            except httpx.HTTPError:
                return False
        return resp.status_code in (200, 201)


class FakeEvolutionClient(EvolutionClient):
    """Records every send_text call for assertions in tests."""

    def __init__(self) -> None:
        super().__init__(base_url='http://fake', api_key='', instance='test')
        self.sent: list[tuple[str, str]] = []

    async def send_text(self, phone: str, text: str) -> bool:
        self.sent.append((phone, text))
        return True
