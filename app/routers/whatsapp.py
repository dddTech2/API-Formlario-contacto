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

    # Cancel any previously pending task for this phone, schedule a fresh one.
    # This guarantees a single active debounce task per phone regardless of
    # how fast messages arrive, avoiding the prior recursive-rearm bug (C3).
    pending = request.app.state.pending_tasks
    prior = pending.get(phone)
    if prior is not None and not prior.done():
        prior.cancel()
    pending[phone] = asyncio.create_task(_schedule_process(request.app, phone, settings.debounce_seconds))
    return {'status': 'queued'}


async def _schedule_process(app, phone: str, debounce_seconds: int) -> None:
    """Wait out the debounce window, then process the buffered messages.

    The caller is responsible for canceling this task if a newer message
    arrives for the same phone before the window expires. We therefore do
    NOT need to re-check ``is_debounced`` here -- the per-phone registry on
    ``app.state.pending_tasks`` ensures only one task survives per phone."""
    try:
        await asyncio.sleep(max(debounce_seconds, 0) + 1)
    except asyncio.CancelledError:
        return
    cache = app.state.session_cache
    await cache.clear_debounce(phone)
    buffer = await cache.flush_buffer(phone)
    # Clear our own slot in the registry
    app.state.pending_tasks.pop(phone, None)
    if not buffer:
        return
    user_text = '\n'.join(buffer)
    whatsapp_client = app.state.whatsapp_client
    # Mark the chat as read (blue ticks) right after debounce, so the user
    # sees immediate acknowledgment.
    try:
        await whatsapp_client.mark_as_read(phone)
    except Exception:
        log.warning('mark_as_read failed for phone=%s', phone)
    try:
        wf = app.state.agent_workflow
        start = time.monotonic()
        result = await asyncio.to_thread(wf.process, phone, user_text)
        latency_ms = int((time.monotonic() - start) * 1000)
        m = app.state.metrics
        # rolling average (simple)
        m['avg_response_latency_ms'] = int((m['avg_response_latency_ms'] + latency_ms) / 2)
        # Typing indicator proportional to reply length, clamped to [0.8s, 5s].
        # We pause for the same duration so the typing effect is visible before
        # the message actually lands.
        delay_ms = min(max(len(result.reply) * 30, 800), 5000)
        try:
            await whatsapp_client.send_typing(phone, delay_ms)
            await asyncio.sleep(delay_ms / 1000)
        except Exception:
            log.warning('send_typing failed for phone=%s', phone)
        await whatsapp_client.send_text(phone, result.reply)
    except Exception as exc:
        # Redact to avoid logging user_text (PII) that may be in the traceback
        log.error('agent processing failed for phone=%s error=%s', phone, type(exc).__name__)
        app.state.metrics['llm_errors_total'] += 1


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
