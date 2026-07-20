from __future__ import annotations

import asyncio
import json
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


def _dbg(settings, msg: str, *args) -> None:
    if getattr(settings, 'whatsapp_debug', False):
        log.info('[DEBUG] ' + msg, *args)


@router.post('/inbox')
async def inbox(
    payload: WebhookPayload,
    request: Request,
    x_evolution_token: str = Header(default=''),
):
    settings = request.app.state.settings

    _dbg(settings, 'incoming payload event=%s instance=%s data=%s',
         payload.event, payload.instance,
         json.dumps(payload.data, ensure_ascii=False, default=str)[:2000])

    if x_evolution_token != settings.evolution_webhook_verify_token:
        _dbg(settings, 'REJECT token mismatch got=%r expected=%r',
             x_evolution_token, settings.evolution_webhook_verify_token)
        raise HTTPException(status_code=401, detail='invalid token')

    if payload.event != 'messages.upsert':
        _dbg(settings, 'IGNORE event!=messages.upsert got=%s', payload.event)
        return {'status': 'ignored'}

    data = payload.data
    key = data.get('key') or {}
    if key.get('fromMe') is True:
        _dbg(settings, 'IGNORE fromMe=True phone=%s', key.get('remoteJid'))
        return {'status': 'ignored'}

    raw_jid = key.get('remoteJid') or ''
    phone = raw_jid.split('@')[0]

    if settings.whatsapp_sandbox_enabled:
        allowed = {p.strip() for p in settings.allowed_phones.split(',') if p.strip()}
        if phone not in allowed:
            _dbg(settings, 'IGNORE sandbox phone=%s not in allowed=%s', phone, sorted(allowed))
            return {'status': 'ignored'}

    # Some WhatsApp messages come as extendedTextMessage, imageMessage, etc.
    # Extract text from any known shape; this is a common silent-fail cause.
    message_block = data.get('message') or {}
    text = (
        message_block.get('conversation')
        or (message_block.get('extendedTextMessage') or {}).get('text')
        or (message_block.get('imageMessage') or {}).get('caption')
        or (message_block.get('videoMessage') or {}).get('caption')
        or ''
    )
    if not text.strip():
        _dbg(settings, 'IGNORE empty text message_keys=%s',
             list(message_block.keys()) if isinstance(message_block, dict) else 'N/A')
        return {'status': 'ignored'}

    _dbg(settings, 'QUEUE phone=%s text=%r debounce=%ss', phone, text[:200], settings.debounce_seconds)

    request.app.state.metrics['messages_received_total'] += 1
    cache = request.app.state.session_cache
    await cache.append_message(phone, text)
    await cache.mark_debounced(phone, ttl=settings.debounce_seconds)

    # Track latest message id from Evolution so we can mark it as read.
    message_id = key.get('id') or ''
    if message_id:
        last_ids = getattr(request.app.state, 'last_message_ids', None)
        if last_ids is None:
            last_ids = {}
            request.app.state.last_message_ids = last_ids
        last_ids[phone] = message_id

    # Cancel any previously pending task for this phone, schedule a fresh one.
    pending = request.app.state.pending_tasks
    prior = pending.get(phone)
    if prior is not None and not prior.done():
        prior.cancel()
    pending[phone] = asyncio.create_task(_schedule_process(request.app, phone, settings.debounce_seconds))
    return {'status': 'queued'}


async def _schedule_process(app, phone: str, debounce_seconds: int) -> None:
    """Wait out the debounce window, then process the buffered messages."""
    settings = app.state.settings
    _dbg(settings, 'TASK start phone=%s sleep=%ss', phone, max(debounce_seconds, 0) + 1)
    try:
        await asyncio.sleep(max(debounce_seconds, 0) + 1)
    except asyncio.CancelledError:
        _dbg(settings, 'TASK cancelled phone=%s (newer message superseded)', phone)
        return
    cache = app.state.session_cache
    await cache.clear_debounce(phone)
    buffer = await cache.flush_buffer(phone)
    app.state.pending_tasks.pop(phone, None)
    if not buffer:
        _dbg(settings, 'TASK empty buffer phone=%s after flush', phone)
        return
    user_text = '\n'.join(buffer)
    _dbg(settings, 'PROCESS phone=%s buffer_count=%d chars=%d', phone, len(buffer), len(user_text))
    whatsapp_client = app.state.whatsapp_client
    # Pass the latest message id(s) so Evolution can mark them as read.
    last_ids = getattr(app.state, 'last_message_ids', {}) or {}
    msg_ids = [last_ids[phone]] if last_ids.get(phone) else []
    try:
        await whatsapp_client.mark_as_read(phone, msg_ids)
    except Exception as exc:
        log.warning('mark_as_read crashed phone=%s err=%s: %s', phone, type(exc).__name__, exc)
    try:
        wf = app.state.agent_workflow
        _dbg(settings, 'WORKFLOW call phone=%s llm=%s', phone, type(wf.llm).__name__)
        start = time.monotonic()
        result = await asyncio.to_thread(wf.process, phone, user_text)
        latency_ms = int((time.monotonic() - start) * 1000)
        m = app.state.metrics
        m['avg_response_latency_ms'] = int((m['avg_response_latency_ms'] + latency_ms) / 2)
        _dbg(settings,
             'WORKFLOW OK phone=%s reply_chars=%d qualified=%s escalated=%s latency_ms=%d',
             phone, len(result.reply), result.qualified, result.escalated, latency_ms)
        delay_ms = min(max(len(result.reply) * 30, 800), 5000)
        try:
            await whatsapp_client.send_typing(phone, delay_ms)
            await asyncio.sleep(delay_ms / 1000)
        except Exception as exc:
            log.warning('send_typing crashed phone=%s err=%s: %s', phone, type(exc).__name__, exc)
        ok = await whatsapp_client.send_text(phone, result.reply)
        _dbg(settings, 'SEND_TEXT result phone=%s ok=%s', phone, ok)
        if not ok:
            app.state.metrics['llm_errors_total'] += 1
    except Exception as exc:
        log.error('agent processing crashed phone=%s err=%s: %s', phone, type(exc).__name__, exc)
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
