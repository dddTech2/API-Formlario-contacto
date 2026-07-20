import asyncio
import pytest
from app.agent.graph import AgentWorkflow, WorkflowResult
from app.services.llm_client import FakeLLM, LLMResponse, ToolCall
from app.services.conversation_store import ConversationStore
from app.services.session_cache import FakeSessionCache
from app.services.notifier import Notifier
from app.services.whatsapp_client import FakeEvolutionClient
from app.email_service import InMemoryEmailSender
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base
import app.models  # noqa


@pytest.fixture()
def session_factory():
    eng = create_engine(
        'sqlite:///:memory:',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, future=True)


@pytest.fixture()
def store(session_factory):
    return ConversationStore(session_factory)


@pytest.fixture()
def notifier():
    return Notifier(
        whatsapp_client=FakeEvolutionClient(),
        email_sender=InMemoryEmailSender(),
        sales_inbox='comercial@nyoholding.com',
        internal_phone='573000000000',
    )


def make_workflow(store, notifier, session_factory, llm):
    return AgentWorkflow(
        llm=llm,
        store=store,
        cache=FakeSessionCache(),
        notifier=notifier,
        session_factory=session_factory,
        stuck_threshold=3,
    )


def test_workflow_qualifies_and_notifies(store, notifier, session_factory):
    llm = FakeLLM()
    llm.queue_response(LLMResponse(
        text='',
        tool_calls=[ToolCall(
            name='qualify_lead',
            args={'full_name': 'Ana', 'service_interest': 'ia-automatizacion', 'company_size': '50-100'},
        )],
    ))
    llm.queue_response(LLMResponse(text='¡Gracias Ana! Un asesor te contactará pronto.'))

    wf = make_workflow(store, notifier, session_factory, llm)
    result = wf.process(phone='573001234567', user_text='Hola, soy Ana')

    assert isinstance(result, WorkflowResult)
    assert result.reply == '¡Gracias Ana! Un asesor te contactará pronto.'
    assert result.qualified is True
    assert len(notifier.whatsapp.sent) == 1


def test_workflow_escalates(store, notifier, session_factory):
    llm = FakeLLM()
    llm.queue_response(LLMResponse(
        text='',
        tool_calls=[ToolCall(name='escalate_human', args={'reason': 'explicit_request'})],
    ))
    llm.queue_response(LLMResponse(text='Te derivamos con un asesor.'))

    wf = make_workflow(store, notifier, session_factory, llm)
    result = wf.process(phone='573001234567', user_text='quiero una persona')

    assert result.escalated is True
    assert len(notifier.whatsapp.sent) == 1


def test_workflow_faq_only(store, notifier, session_factory):
    llm = FakeLLM()
    llm.queue_response(LLMResponse(text='N&O ofrece software, IA, datos, cloud y web.'))
    wf = make_workflow(store, notifier, session_factory, llm)
    result = wf.process(phone='573001234567', user_text='qué hacen?')
    assert result.reply.startswith('N&O ofrece')
    assert result.qualified is False
    assert len(notifier.whatsapp.sent) == 0


def test_workflow_continues_if_notifier_raises(store, notifier, session_factory, monkeypatch):
    """If notifier raises, the workflow still returns a reply to the user."""
    async def boom(lead):
        raise RuntimeError('notifier exploded')
    monkeypatch.setattr(notifier, 'notify_qualified', boom)

    llm = FakeLLM()
    llm.queue_response(LLMResponse(
        text='',
        tool_calls=[ToolCall(
            name='qualify_lead',
            args={'full_name': 'Ana', 'service_interest': 'ia-automatizacion', 'company_size': '50'},
        )],
    ))
    llm.queue_response(LLMResponse(text='¡Gracias Ana!'))

    wf = AgentWorkflow(
        llm=llm, store=store, cache=FakeSessionCache(), notifier=notifier,
        session_factory=session_factory, stuck_threshold=3,
    )
    # Must not raise even though notifier throws
    result = wf.process(phone='573001234567', user_text='Hola soy Ana')
    assert isinstance(result, WorkflowResult)
    assert result.reply == '¡Gracias Ana!'
    assert result.qualified is True


def test_qualified_lead_with_empty_email_skips_prospect_confirmation(store, notifier, session_factory):
    """Qualified leads from WhatsApp have no email; the notifier must not try to send a prospect confirmation."""
    llm = FakeLLM()
    llm.queue_response(LLMResponse(
        text='',
        tool_calls=[ToolCall(
            name='qualify_lead',
            args={'full_name': 'Ana', 'service_interest': 'ia-automatizacion', 'company_size': '50'},
        )],
    ))
    llm.queue_response(LLMResponse(text='¡Listo!'))

    wf = AgentWorkflow(
        llm=llm, store=store, cache=FakeSessionCache(), notifier=notifier,
        session_factory=session_factory, stuck_threshold=3,
    )
    wf.process(phone='573001234567', user_text='Hola soy Ana')

    # The InMemoryEmailSender should only have the internal (sales) message, not prospect confirmation
    sales_messages = [m for m in notifier.email.messages if m['kind'] == 'internal']
    confirm_messages = [m for m in notifier.email.messages if m['kind'] == 'confirmation']
    assert len(sales_messages) >= 1  # internal sales email sent
    assert len(confirm_messages) == 0  # NO prospect confirmation (empty email)


def test_workflow_falls_back_after_max_iterations(store, notifier, session_factory):
    """When the LLM keeps returning tool calls forever, the workflow eventually
    returns the fallback message instead of looping forever."""
    from app.services.llm_client import FakeLLM, LLMResponse, ToolCall
    from app.agent.graph import AgentWorkflow
    from app.services.session_cache import FakeSessionCache

    llm = FakeLLM()
    # Queue 5 tool-call responses; max_iterations is 3, so we hit the fallback
    for _ in range(5):
        llm.queue_response(LLMResponse(
            text='',
            tool_calls=[ToolCall(
                name='faq_lookup',
                args={'topic': 'servicios'},
            )],
        ))

    wf = AgentWorkflow(
        llm=llm, store=store, cache=FakeSessionCache(), notifier=notifier,
        session_factory=session_factory, stuck_threshold=3, max_iterations=3,
    )
    result = wf.process(phone='573001234567', user_text='loop test')
    assert 'asesor' in result.reply.lower() or 'pronto' in result.reply.lower()  # fallback mentions "asesor" or "pronto"
