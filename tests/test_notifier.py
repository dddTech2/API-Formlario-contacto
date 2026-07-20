import asyncio
import pytest
from app.services.notifier import Notifier
from app.services.whatsapp_client import FakeEvolutionClient
from app.email_service import InMemoryEmailSender
from app.models import Lead


def make_lead(**kwargs):
    base = dict(
        full_name='Ana Pérez',
        email='ana@x.com',
        phone='+57 1',
        service_interest='ia-automatizacion',
        project_brief='Descripción del proyecto.',
        source='whatsapp',
        whatsapp_phone='573001234567',
    )
    base.update(kwargs)
    return Lead(**base)


def test_notify_qualified_sends_whatsapp_and_email():
    whatsapp = FakeEvolutionClient()
    email = InMemoryEmailSender()
    notifier = Notifier(
        whatsapp_client=whatsapp,
        email_sender=email,
        sales_inbox='comercial@nyoholding.com',
        internal_phone='573000000000',
    )
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(notifier.notify_qualified(make_lead()))
    finally:
        loop.close()
    # WhatsApp notification fired once to internal_phone
    assert len(whatsapp.sent) == 1
    assert whatsapp.sent[0][0] == '573000000000'
    assert 'Ana' in whatsapp.sent[0][1]
    # Email fired (at least to sales_inbox)
    assert any(m['to'] == 'comercial@nyoholding.com' for m in email.messages)


def test_notify_handoff_sends_whatsapp_only():
    whatsapp = FakeEvolutionClient()
    email = InMemoryEmailSender()
    notifier = Notifier(
        whatsapp_client=whatsapp,
        email_sender=email,
        sales_inbox='comercial@nyoholding.com',
        internal_phone='573000000000',
    )
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(
            notifier.notify_handoff(make_lead(), reason='explicit_request')
        )
    finally:
        loop.close()
    assert len(whatsapp.sent) == 1
    assert email.messages == []


def test_notify_qualified_also_messages_customer():
    """When customer_handoff_message is set, qualified lead gets a WA too."""
    whatsapp = FakeEvolutionClient()
    email = InMemoryEmailSender()
    notifier = Notifier(
        whatsapp_client=whatsapp,
        email_sender=email,
        sales_inbox='comercial@nyoholding.com',
        internal_phone='573000000000',
        customer_handoff_message='Te pasamos con un humano.',
    )
    lead = make_lead(whatsapp_phone='573001234567')
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(notifier.notify_qualified(lead))
    finally:
        loop.close()
    # First send -> internal, second -> customer
    assert len(whatsapp.sent) == 2
    assert whatsapp.sent[0][0] == '573000000000'
    assert whatsapp.sent[1][0] == '573001234567'
    assert whatsapp.sent[1][1] == 'Te pasamos con un humano.'


def test_notify_handoff_also_messages_customer():
    """Handoff should also reach the customer."""
    whatsapp = FakeEvolutionClient()
    email = InMemoryEmailSender()
    notifier = Notifier(
        whatsapp_client=whatsapp,
        email_sender=email,
        sales_inbox='comercial@nyoholding.com',
        internal_phone='573000000000',
        customer_handoff_message='Te pasamos con un humano.',
    )
    lead = make_lead(whatsapp_phone='573001234567')
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(notifier.notify_handoff(lead, reason='explicit_request'))
    finally:
        loop.close()
    assert len(whatsapp.sent) == 2
    assert whatsapp.sent[0][0] == '573000000000'
    assert whatsapp.sent[1][0] == '573001234567'


def test_notify_skips_customer_message_when_empty():
    """No customer_handoff_message -> backwards-compat single internal send."""
    whatsapp = FakeEvolutionClient()
    email = InMemoryEmailSender()
    notifier = Notifier(
        whatsapp_client=whatsapp,
        email_sender=email,
        sales_inbox='comercial@nyoholding.com',
        internal_phone='573000000000',
    )
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(notifier.notify_qualified(make_lead()))
    finally:
        loop.close()
    assert len(whatsapp.sent) == 1
    assert whatsapp.sent[0][0] == '573000000000'
