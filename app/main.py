from __future__ import annotations

from collections import defaultdict, deque
from time import monotonic

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import init_schema, make_engine, make_session_factory
from app.models import Lead, LeadRequest, LeadResponse, SMTPFailure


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

    def get_db() -> Session:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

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

    @app.get('/health')
    def health() -> dict[str, str]:
        return {'status': 'ok'}

    @app.post('/api/v1/leads', response_model=LeadResponse, status_code=201)
    def create_lead(
        payload: LeadRequest,
        request: Request,
        db: Session = Depends(get_db),
    ):
        if payload.website.strip():
            raise HTTPException(status_code=422, detail='Honeypot triggered')

        ip = get_request_ip(request)
        if rate_limit_exceeded(ip):
            raise HTTPException(
                status_code=429,
                detail='Too many requests. Please try again later.',
            )

        lead = Lead(
            full_name=payload.full_name,
            email=str(payload.email),
            phone=payload.phone,
            service_interest=payload.service_interest,
            project_brief=payload.project_brief,
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)

        try:
            app.state.email_sender.send_notifications(lead)
        except SMTPFailure:
            lead.internal_notified = False
            lead.prospect_confirmed = False
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail='Lead stored but notification delivery failed.',
            )

        db.refresh(lead)
        return lead

    return app


app = create_app()
