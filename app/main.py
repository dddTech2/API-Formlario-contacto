from __future__ import annotations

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

    @app.get('/health')
    def health() -> dict[str, str]:
        return {'status': 'ok'}

    return app


app = create_app()
