from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix='/api/v1/whatsapp', tags=['whatsapp'])
log = logging.getLogger('whatsapp')


class WebhookPayload(BaseModel):
    event: str
    instance: str
    data: dict[str, Any]


@router.post('/inbox')
async def inbox(
    payload: WebhookPayload,
    request: Request,
    x_evolution_token: str = Header(default=''),
):
    settings = request.app.state.settings

    if x_evolution_token != settings.evolution_webhook_verify_token:
        raise HTTPException(status_code=401, detail='invalid token')

    if payload.event != 'messages.upsert':
        return {'status': 'ignored'}

    data = payload.data
    key = data.get('key') or {}
    if key.get('fromMe') is True:
        return {'status': 'ignored'}

    raw_jid = key.get('remoteJid') or ''
    phone = raw_jid.split('@')[0]

    if settings.whatsapp_sandbox_enabled:
        allowed = {p.strip() for p in settings.allowed_phones.split(',') if p.strip()}
        if phone not in allowed:
            return {'status': 'ignored'}

    message_block = data.get('message') or {}
    text = message_block.get('conversation') or ''
    if not text.strip():
        return {'status': 'ignored'}

    cache = request.app.state.session_cache
    await cache.append_message(phone, text)
    await cache.mark_debounced(phone, ttl=settings.debounce_seconds)

    asyncio.create_task(_schedule_process(request.app, phone, settings.debounce_seconds))
    return {'status': 'queued'}


async def _schedule_process(app, phone: str, debounce_seconds: int) -> None:
    await asyncio.sleep(debounce_seconds + 1)
    cache = app.state.session_cache
    if await cache.is_debounced(phone):
        asyncio.create_task(_schedule_process(app, phone, debounce_seconds))
        return
    await cache.clear_debounce(phone)
    buffer = await cache.flush_buffer(phone)
    if not buffer:
        return
    user_text = '\n'.join(buffer)
    try:
        wf = app.state.agent_workflow
        result = await asyncio.to_thread(wf.process, phone, user_text)
        await app.state.whatsapp_client.send_text(phone, result.reply)
    except Exception:
        log.exception('agent processing failed for %s', phone)


@router.get('/health')
def health(request: Request) -> dict:
    settings = request.app.state.settings
    return {
        'status': 'ok',
        'evolution_api': 'configured' if settings.evolution_api_key else 'missing',
        'redis': 'configured' if settings.redis_url else 'missing',
        'gemini': 'configured' if settings.gemini_api_key else 'missing',
    }


@router.get('/metrics')
def metrics(request: Request) -> dict:
    return dict(request.app.state.metrics)
