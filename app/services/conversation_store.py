from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Conversation, Message


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ConversationStore:
    def __init__(self, session_factory: sessionmaker) -> None:
        self._factory = session_factory

    def get_or_create(self, phone: str) -> Conversation:
        with self._factory() as db:
            conv = db.query(Conversation).filter_by(phone=phone).first()
            if conv is None:
                conv = Conversation(
                    id=str(uuid.uuid4()),
                    phone=phone,
                    current_node='triage',
                    status='active',
                )
                db.add(conv)
                db.commit()
                db.refresh(conv)
            db.expunge(conv)
            return conv

    def append_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        tool_name: str | None = None,
    ) -> None:
        with self._factory() as db:
            db.add(Message(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                role=role,
                content=content,
                tool_name=tool_name,
            ))
            db.query(Conversation).filter_by(id=conversation_id).update(
                {'updated_at': _utcnow()}
            )
            db.commit()

    def history(self, conversation_id: str, limit: int = 10) -> list[dict]:
        with self._factory() as db:
            rows = (
                db.query(Message)
                .filter_by(conversation_id=conversation_id)
                .order_by(Message.created_at.desc())
                .limit(limit)
                .all()
            )
            return [{'role': r.role, 'content': r.content} for r in reversed(rows)]

    def update_node(self, conversation_id: str, node: str) -> None:
        with self._factory() as db:
            db.query(Conversation).filter_by(id=conversation_id).update(
                {'current_node': node, 'updated_at': _utcnow()}
            )
            db.commit()

    def update_status(self, conversation_id: str, status: str) -> None:
        with self._factory() as db:
            db.query(Conversation).filter_by(id=conversation_id).update(
                {'status': status, 'updated_at': _utcnow()}
            )
            db.commit()

    def attach_lead(self, conversation_id: str, lead_id: int) -> None:
        with self._factory() as db:
            db.query(Conversation).filter_by(id=conversation_id).update({'lead_id': lead_id})
            db.commit()
