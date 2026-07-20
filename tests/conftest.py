import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.main import create_app
from app.models import Lead  # noqa: F401  register table
from app.email_service import InMemoryEmailSender


@pytest.fixture()
def engine():
    eng = create_engine(
        'sqlite:///:memory:',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    sess = factory()
    yield sess
    sess.close()


@pytest.fixture()
def email_sender():
    return InMemoryEmailSender()


@pytest.fixture()
def failing_email_sender():
    sender = InMemoryEmailSender()
    sender.fail = True
    return sender


@pytest.fixture()
def client(engine, email_sender, monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv('EVOLUTION_WEBHOOK_VERIFY_TOKEN', 'test-token')
    monkeypatch.setenv('WHATSAPP_SANDBOX_ENABLED', 'true')
    monkeypatch.setenv('ALLOWED_PHONES', '573001234567')
    monkeypatch.setenv('EVOLUTION_API_KEY', '')   # forces FakeEvolutionClient
    monkeypatch.setenv('GEMINI_API_KEY', '')      # forces FakeLLM
    monkeypatch.setenv('REDIS_URL', '')            # forces FakeSessionCache
    monkeypatch.setenv('DEBOUNCE_SECONDS', '0')    # background task completes instantly
    monkeypatch.setenv('INTERNAL_PHONE', '573000000000')
    from app.config import Settings
    settings = Settings()
    app = create_app(engine=engine, email_sender=email_sender, settings=settings)
    # Reset per-app rate-limit buckets so each test starts fresh
    app.state.rate_buckets.clear()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def failing_client(engine, failing_email_sender, monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv('EVOLUTION_WEBHOOK_VERIFY_TOKEN', 'test-token')
    monkeypatch.setenv('WHATSAPP_SANDBOX_ENABLED', 'true')
    monkeypatch.setenv('ALLOWED_PHONES', '573001234567')
    monkeypatch.setenv('EVOLUTION_API_KEY', '')
    monkeypatch.setenv('GEMINI_API_KEY', '')
    monkeypatch.setenv('REDIS_URL', '')
    monkeypatch.setenv('DEBOUNCE_SECONDS', '0')
    monkeypatch.setenv('INTERNAL_PHONE', '573000000000')
    from app.config import Settings
    settings = Settings()
    app = create_app(engine=engine, email_sender=failing_email_sender, settings=settings)
    app.state.rate_buckets.clear()
    with TestClient(app) as c:
        yield c


def valid_payload(**overrides):
    payload = {
        'full_name': 'Ana Pérez',
        'email': 'ana@empresa.com',
        'phone': '+57 300 123 4567',
        'service_interest': 'ia-automatizacion',
        'project_brief': 'Buscamos automatizar atención al cliente con IA y CRM.',
        'website': '',
    }
    payload.update(overrides)
    return payload
