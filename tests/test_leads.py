import pytest
from app.models import Lead
from tests.conftest import valid_payload


def test_valid_lead_is_persisted(client, session, email_sender):
    response = client.post('/api/v1/leads', json=valid_payload())
    assert response.status_code == 201
    assert session.query(Lead).count() == 1
    persisted = session.query(Lead).first()
    assert persisted.full_name == 'Ana Pérez'
    assert persisted.email == 'ana@empresa.com'


def test_honeypot_lead_is_rejected(client, session):
    payload = valid_payload(website='bot.example')
    response = client.post('/api/v1/leads', json=payload)
    assert response.status_code == 422
    assert session.query(Lead).count() == 0


def test_missing_required_field_returns_422(client, session):
    payload = valid_payload()
    payload.pop('project_brief')
    response = client.post('/api/v1/leads', json=payload)
    assert response.status_code == 422


def test_invalid_service_interest_returns_422(client, session):
    payload = valid_payload(service_interest='not-a-real-service')
    response = client.post('/api/v1/leads', json=payload)
    assert response.status_code == 422


def test_invalid_email_returns_422(client, session):
    payload = valid_payload(email='not-an-email')
    response = client.post('/api/v1/leads', json=payload)
    assert response.status_code == 422


def test_brief_too_short_returns_422(client, session):
    payload = valid_payload(project_brief='corto')
    response = client.post('/api/v1/leads', json=payload)
    assert response.status_code == 422


def test_valid_lead_notifies_sales_and_confirms_prospect(client, session, email_sender):
    response = client.post('/api/v1/leads', json=valid_payload())
    assert response.status_code == 201
    # Two messages: internal (sales) + confirmation (prospect)
    assert len(email_sender.messages) == 2
    kinds = [m['kind'] for m in email_sender.messages]
    assert kinds == ['internal', 'confirmation']
    assert email_sender.recipients == ['comercial@nyoholding.com', 'ana@empresa.com']
    # Both notifications reference the same lead
    assert email_sender.leads[0].id == email_sender.leads[1].id


def test_smtp_failure_returns_503_after_persisting_lead(failing_client, session):
    response = failing_client.post('/api/v1/leads', json=valid_payload())
    assert response.status_code == 503
    assert session.query(Lead).count() == 1


def test_sixth_request_from_same_ip_is_rate_limited(client):
    for _ in range(5):
        assert client.post('/api/v1/leads', json=valid_payload()).status_code == 201
    assert client.post('/api/v1/leads', json=valid_payload()).status_code == 429


def test_cors_header_present_on_preflight(client):
    response = client.options(
        '/api/v1/leads',
        headers={
            'Origin': 'https://nyoholding.com',
            'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'content-type',
        },
    )
    assert response.status_code in (200, 204)
    assert response.headers.get('access-control-allow-origin') == 'https://nyoholding.com'
