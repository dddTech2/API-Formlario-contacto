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
