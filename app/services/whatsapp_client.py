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

    async def mark_as_read(self, phone: str, message_ids: list[str] | None = None) -> bool:
        """Mark the chat with `phone` as read (blue ticks).

        Evolution API endpoint: POST /chat/markMessageAsRead/{instance}
        Body: { "readMessages": [ { "remoteJid": "<phone>@s.whatsapp.net",
                                    "fromMe": false, "id": "<message_id>" } ] }
        Requires at least one message id; if none is provided we skip the call.
        """
        if not message_ids:
            log.info('mark_as_read SKIP phone=%s no message_ids', phone)
            return False
        url = f'{self.base_url}/chat/markMessageAsRead/{self.instance}'
        headers = {'apikey': self.api_key, 'Content-Type': 'application/json'}
        remote_jid = f'{phone}@s.whatsapp.net'
        payload = {
            'readMessages': [
                {'remoteJid': remote_jid, 'fromMe': False, 'id': mid}
                for mid in message_ids
            ]
        }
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
            log.info('mark_as_read OK phone=%s ids=%d', phone, len(message_ids))
        return resp.status_code in (200, 201)

    async def send_typing(self, phone: str, delay_ms: int) -> bool:
        """Emit a 'composing' presence indicator.

        Evolution API endpoint: POST /chat/sendPresence/{instance}
        Body: { "number": "<phone>", "presence": "composing", "delay": <ms> }
        Evolution itself shows the typing indicator for `delay` ms.
        """
        url = f'{self.base_url}/chat/sendPresence/{self.instance}'
        headers = {'apikey': self.api_key, 'Content-Type': 'application/json'}
        payload = {'number': phone, 'presence': 'composing', 'delay': delay_ms}
        async with httpx.AsyncClient(timeout=10) as http:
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
        self.read_marks: list[tuple[str, list[str]]] = []
        self.typing: list[tuple[str, int]] = []

    async def send_text(self, phone: str, text: str) -> bool:
        self.sent.append((phone, text))
        return True

    async def mark_as_read(self, phone: str, message_ids: list[str] | None = None) -> bool:
        self.read_marks.append((phone, message_ids or []))
        return True

    async def send_typing(self, phone: str, delay_ms: int) -> bool:
        self.typing.append((phone, delay_ms))
        return True
