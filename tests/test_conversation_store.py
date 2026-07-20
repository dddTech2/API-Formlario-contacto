import pytest
from app.services.conversation_store import ConversationStore
from app.models import Conversation, Message
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base
import app.models  # noqa: register tables


@pytest.fixture()
def store():
    eng = create_engine(
        'sqlite:///:memory:',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, future=True)
    return ConversationStore(factory)


def test_get_or_create_conversation_creates_once(store):
    c1 = store.get_or_create('573001234567')
    c2 = store.get_or_create('573001234567')
    assert c1.id == c2.id


def test_append_messages_and_history(store):
    conv = store.get_or_create('573001234567')
    store.append_message(conv.id, 'user', 'Hola')
    store.append_message(conv.id, 'assistant', '¿Cómo te llamas?')
    history = store.history(conv.id, limit=10)
    assert [m['role'] for m in history] == ['user', 'assistant']
    assert history[0]['content'] == 'Hola'


def test_history_respects_limit(store):
    conv = store.get_or_create('573001234567')
    for i in range(15):
        store.append_message(conv.id, 'user', f'm{i}')
    history = store.history(conv.id, limit=5)
    assert len(history) == 5
    assert history[-1]['content'] == 'm14'


def test_update_node_and_status(store):
    conv = store.get_or_create('573001234567')
    store.update_node(conv.id, 'qualifying')
    store.update_status(conv.id, 'paused')
    fresh = store.get_or_create('573001234567')
    assert fresh.current_node == 'qualifying'
    assert fresh.status == 'paused'
