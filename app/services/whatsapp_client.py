from __future__ import annotations

import logging

import httpx

log = logging.getLogger('whatsapp.evolution')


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
            except httpx.HTTPError as exc:
                log.error('send_text HTTP error phone=%s url=%s err=%s', phone, url, type(exc).__name__)
                return False
        if resp.status_code not in (200, 201):
            log.error(
                'send_text NON-2xx phone=%s status=%s body=%s',
                phone, resp.status_code, resp.text[:500],
            )
        else:
            log.info('send_text OK phone=%s bytes=%d', phone, len(text))
        return resp.status_code in (200, 201)

    async def mark_as_read(self, phone: str) -> bool:
        """Mark the chat with `phone` as read (blue ticks)."""
        url = f'{self.base_url}/chat/markChatAsRead/{self.instance}'
        headers = {'apikey': self.api_key, 'Content-Type': 'application/json'}
        payload = {'readMessages': 'true', 'number': phone}
        async with httpx.AsyncClient(timeout=10) as http:
            try:
                resp = await http.post(url, json=payload, headers=headers)
            except httpx.HTTPError as exc:
                log.error('mark_as_read HTTP error phone=%s err=%s', phone, type(exc).__name__)
                return False
        if resp.status_code not in (200, 201):
            log.warning(
                'mark_as_read NON-2xx phone=%s status=%s body=%s',
                phone, resp.status_code, resp.text[:300],
            )
        else:
            log.info('mark_as_read OK phone=%s', phone)
        return resp.status_code in (200, 201)

    async def send_typing(self, phone: str, delay_ms: int) -> bool:
        """Emit a 'composing' presence indicator for `delay_ms` milliseconds."""
        url = f'{self.base_url}/chat/sendPresence/{self.instance}'
        headers = {'apikey': self.api_key, 'Content-Type': 'application/json'}
        payload = {'number': phone, 'presence': 'composing', 'delay': delay_ms}
        async with httpx.AsyncClient(timeout=max(delay_ms / 1000 + 5, 15)) as http:
            try:
                resp = await http.post(url, json=payload, headers=headers)
            except httpx.HTTPError as exc:
                log.error('send_typing HTTP error phone=%s err=%s', phone, type(exc).__name__)
                return False
        if resp.status_code not in (200, 201):
            log.warning(
                'send_typing NON-2xx phone=%s status=%s body=%s',
                phone, resp.status_code, resp.text[:300],
            )
        else:
            log.info('send_typing OK phone=%s delay_ms=%d', phone, delay_ms)
        return resp.status_code in (200, 201)


class FakeEvolutionClient(EvolutionClient):
    """Records every send_text call for assertions in tests."""

    def __init__(self) -> None:
        super().__init__(base_url='http://fake', api_key='', instance='test')
        self.sent: list[tuple[str, str]] = []
        self.read_marks: list[str] = []
        self.typing: list[tuple[str, int]] = []

    async def send_text(self, phone: str, text: str) -> bool:
        self.sent.append((phone, text))
        return True

    async def mark_as_read(self, phone: str) -> bool:
        self.read_marks.append(phone)
        return True

    async def send_typing(self, phone: str, delay_ms: int) -> bool:
        self.typing.append((phone, delay_ms))
        return True
