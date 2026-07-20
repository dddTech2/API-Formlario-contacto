from __future__ import annotations

import asyncio
import logging
import time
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

    request.app.state.metrics['messages_received_total'] += 1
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
        start = time.monotonic()
        result = await asyncio.to_thread(wf.process, phone, user_text)
        latency_ms = int((time.monotonic() - start) * 1000)
        m = app.state.metrics
        # rolling average (simple)
        m['avg_response_latency_ms'] = int((m['avg_response_latency_ms'] + latency_ms) / 2)
        await app.state.whatsapp_client.send_text(phone, result.reply)
    except Exception:
        app.state.metrics['llm_errors_total'] += 1
        log.exception('agent processing failed for %s', phone)


@router.get('/health')
async def health(request: Request) -> dict:
    import redis.asyncio as aioredis
    import httpx
    settings = request.app.state.settings

    # Redis ping
    redis_status = 'missing'
    if settings.redis_url:
        try:
            r = aioredis.from_url(settings.redis_url, decode_responses=True)
            try:
                await r.ping()
                redis_status = 'reachable'
            finally:
                await r.aclose()
        except Exception:
            redis_status = 'unreachable'

    # Evolution ping (lightweight GET on base_url root)
    evolution_status = 'missing'
    if settings.evolution_api_key:
        try:
            async with httpx.AsyncClient(timeout=5) as http:
                resp = await http.get(
                    f'{settings.evolution_url.rstrip("/")}/instance/connectionState/{settings.evolution_instance}',
                    headers={'apikey': settings.evolution_api_key},
                )
                evolution_status = 'reachable' if resp.status_code < 500 else 'unreachable'
        except Exception:
            evolution_status = 'unreachable'

    # Gemini config check (don't actually call API to save quota)
    gemini_status = 'configured' if settings.gemini_api_key else 'missing'

    all_ok = (redis_status in ('reachable', 'missing') and
              evolution_status in ('reachable', 'missing') and
              gemini_status != 'missing')
    return {
        'status': 'ok' if all_ok else 'degraded',
        'evolution_api': evolution_status,
        'redis': redis_status,
        'gemini': gemini_status,
    }


@router.get('/metrics')
def metrics(request: Request) -> dict:
    return dict(request.app.state.metrics)
