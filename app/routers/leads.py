from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.models import Lead, LeadRequest, LeadResponse, SMTPFailure

router = APIRouter(prefix='/api/v1', tags=['leads'])


@router.post('/leads', response_model=LeadResponse, status_code=201)
def create_lead(
    payload: LeadRequest,
    request: Request,
):
    """
    Create a new lead.

    DEVIATION FROM TASK SPEC:
        The original spec tried to inject the DB session via
        `db: Session = Depends(lambda: None)` and have main.py wire it
        through `app.dependency_overrides[Depends(lambda: None)] = get_db`.
        That mechanism does not work in FastAPI: `dependency_overrides`
        is keyed by the dependency *callable*, not by the `Depends(...)`
        wrapper, so the literal `None` returned by the lambda reached the
        route, producing `AttributeError: 'NoneType' object has no
        attribute 'add'`.

        The Task 3 spec explicitly anticipates this failure and prescribes
        the alternative used here: open the session directly from
        `request.app.state.session_factory()`. This keeps the router
        decoupled from main.py internals (it only depends on attributes
        already published on `app.state`).
    """
    app = request.app
    settings = app.state.settings

    if payload.website.strip():
        raise HTTPException(status_code=422, detail='Honeypot triggered')

    ip = app.state.get_request_ip(request)
    if app.state.rate_limit_exceeded(ip):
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

    session_factory = app.state.session_factory
    db = session_factory()
    try:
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
    finally:
        db.close()
