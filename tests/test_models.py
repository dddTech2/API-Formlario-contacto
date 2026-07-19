from datetime import datetime
from app.models import Lead, Conversation, Message


def test_lead_has_whatsapp_columns():
    lead = Lead(
        full_name='Ana',
        email='ana@x.com',
        phone='+57 1',
        service_interest='ia-automatizacion',
        project_brief='Una descripción válida.',
        source='whatsapp',
        whatsapp_phone='573001234567',
        qualification_status='qualified',
        company_size='50-100',
        requires_human=False,
        first_contact_at=None,
    )
    assert lead.source == 'whatsapp'
    assert lead.qualification_status == 'qualified'


def test_conversation_message_relations():
    conv = Conversation(phone='573001234567', current_node='triage')
    msg = Message(conversation=conv, role='user', content='Hola')
    assert msg.conversation is conv
