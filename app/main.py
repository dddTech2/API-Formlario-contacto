from __future__ import annotations

import asyncio
import logging
from collections import defaultdict, deque
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.engine import Engine

from app.config import Settings, get_settings
from app.database import init_schema, make_engine, make_session_factory
from app.routers.leads import router as leads_router


def create_app(
    *,
    engine: Engine | None = None,
    email_sender=None,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    engine = engine or make_engine()
    init_schema(engine)
    session_factory = make_session_factory(engine)

    # Configure whatsapp namespace loggers to INFO so _dbg() / OK logs show.
    # Without this, Python defaults to WARNING and silently drops every
    # log.info(...) call -- which is why [DEBUG] lines and send_text OK never
    # appeared in production even with WHATSAPP_DEBUG=true.
    logging.basicConfig(level=logging.INFO)
    for name in ('whatsapp', 'whatsapp.evolution', 'whatsapp.llm'):
        logging.getLogger(name).setLevel(logging.INFO)

    if email_sender is None:
        from app.email_service import SMTPEmailSender
        email_sender = SMTPEmailSender(settings)

    app = FastAPI(title=settings.app_name)
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.email_sender = email_sender
    app.state.settings = settings
    app.state.rate_buckets: dict[str, deque[float]] = defaultdict(deque)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.allowed_origin.split(',') if o.strip()],
        allow_methods=['POST', 'GET', 'OPTIONS'],
        allow_headers=['*'],
    )

    def get_request_ip(request: Request) -> str:
        forwarded = request.headers.get('x-forwarded-for')
        if forwarded:
            return forwarded.split(',')[0].strip()
        return request.client.host if request.client else 'unknown'

    def rate_limit_exceeded(ip: str) -> bool:
        now = monotonic()
        bucket = app.state.rate_buckets[ip]
        while bucket and now - bucket[0] >= 3600:
            bucket.popleft()
        if len(bucket) >= settings.rate_limit_per_hour:
            return True
        bucket.append(now)
        return False

    app.state.get_request_ip = get_request_ip
    app.state.rate_limit_exceeded = rate_limit_exceeded

    # session_factory is already exposed on app.state; routers obtain a
    # Session via request.app.state.session_factory().
    app.include_router(leads_router)

    # --- WhatsApp agent dependencies ---
    from app.services.session_cache import SessionCache, FakeSessionCache
    from app.services.llm_client import GeminiClient, FakeLLM
    from app.services.whatsapp_client import EvolutionClient, FakeEvolutionClient
    from app.services.conversation_store import ConversationStore
    from app.services.notifier import Notifier
    from app.agent.graph import AgentWorkflow

    use_real_redis = bool(settings.redis_url) and 'localhost' not in settings.redis_url

    if use_real_redis:
        try:
            app.state.session_cache = SessionCache(
                settings.redis_url,
                debounce_seconds=settings.debounce_seconds,
                ttl_hours=settings.session_ttl_hours,
            )
        except Exception:
            app.state.session_cache = FakeSessionCache()
    else:
        app.state.session_cache = FakeSessionCache()

    if settings.gemini_api_key:
        try:
            app.state.llm = GeminiClient(
                api_key=settings.gemini_api_key,
                model=settings.gemini_model,
                temperature=settings.llm_temperature,
            )
        except Exception:
            app.state.llm = FakeLLM()
    else:
        app.state.llm = FakeLLM()

    if settings.evolution_api_key:
        app.state.whatsapp_client = EvolutionClient(
            base_url=settings.evolution_url,
            api_key=settings.evolution_api_key,
            instance=settings.evolution_instance,
        )
    else:
        app.state.whatsapp_client = FakeEvolutionClient()

    app.state.conversation_store = ConversationStore(session_factory)
    app.state.notifier = Notifier(
        whatsapp_client=app.state.whatsapp_client,
        email_sender=email_sender,
        sales_inbox=settings.sales_inbox,
        internal_phone=settings.internal_phone,
        customer_handoff_message=settings.handoff_message,
    )
    app.state.metrics = {
        'messages_received_total': 0,
        'conversations_active': 0,
        'qualified_leads_total': 0,
        'handoffs_total': 0,
        'llm_errors_total': 0,
        'avg_response_latency_ms': 0,
    }
    # Per-phone registry of pending debounce tasks. Each new message for a
    # phone cancels any prior pending task before scheduling a fresh one,
    # guaranteeing a single active task per phone.
    app.state.pending_tasks: dict[str, asyncio.Task] = {}
    app.state.agent_workflow = AgentWorkflow(
        llm=app.state.llm,
        store=app.state.conversation_store,
        cache=app.state.session_cache,
        notifier=app.state.notifier,
        session_factory=session_factory,
        stuck_threshold=settings.stuck_threshold,
        metrics=app.state.metrics,
    )

    from app.routers.whatsapp import router as whatsapp_router
    app.include_router(whatsapp_router)

    @app.get('/health')
    def health() -> dict[str, str]:
        return {'status': 'ok'}

    return app


app = create_app()
