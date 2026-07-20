from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.agent.prompts import build_messages
from app.agent.tools import (
    build_tool_schemas,
    handle_qualify_lead,
    handle_escalate_human,
    handle_faq_lookup,
)
from app.models import Lead
from app.services.conversation_store import ConversationStore
from app.services.llm_client import LLMClient
from app.services.session_cache import SessionCache
from app.services.notifier import Notifier


@dataclass
class WorkflowResult:
    reply: str
    qualified: bool = False
    escalated: bool = False


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AgentWorkflow:
    """Orchestrates one turn: load context -> call LLM -> execute tools -> loop."""

    def __init__(
        self,
        llm: LLMClient,
        store: ConversationStore,
        cache: SessionCache,
        notifier: Notifier,
        session_factory: sessionmaker,
        stuck_threshold: int = 3,
        max_iterations: int = 3,
        metrics: dict | None = None,
    ) -> None:
        self.llm = llm
        self.store = store
        self.cache = cache
        self.notifier = notifier
        self.session_factory = session_factory
        self.stuck_threshold = stuck_threshold
        self.max_iterations = max_iterations
        self.metrics = metrics
        self.schemas = build_tool_schemas()

    def process(self, phone: str, user_text: str) -> WorkflowResult:
        conv = self.store.get_or_create(phone)
        self.store.append_message(conv.id, 'user', user_text)
        history = self.store.history(conv.id, limit=10)

        qualified = False
        escalated = False

        for iteration in range(self.max_iterations):
            messages = build_messages(history, user_text if iteration == 0 else '')
            resp = self.llm.generate(messages, tools=self.schemas)

            if not resp.tool_calls:
                self.store.append_message(conv.id, 'assistant', resp.text)
                return WorkflowResult(
                    reply=resp.text, qualified=qualified, escalated=escalated,
                )

            for tc in resp.tool_calls:
                tool_reply, persist_lead = self._dispatch_tool(tc, phone, conv)
                if persist_lead is not None:
                    if persist_lead == 'qualified':
                        qualified = True
                    elif persist_lead == 'escalated':
                        escalated = True
                history.append({'role': 'tool', 'content': tool_reply})

        fallback = 'Gracias por tu mensaje. Un asesor te contactara en breve.'
        self.store.append_message(conv.id, 'assistant', fallback)
        return WorkflowResult(reply=fallback, qualified=qualified, escalated=escalated)

    def _dispatch_tool(self, tool_call, phone: str, conv) -> tuple[str, str | None]:
        name = tool_call.name
        args = tool_call.args or {}
        if name == 'qualify_lead':
            qr = handle_qualify_lead(**args)
            lead = self._persist_qualified_lead(phone, qr)
            try:
                self._run_async(self.notifier.notify_qualified(lead))
            except Exception:
                # notification failure must not block the user reply
                pass
            if self.metrics is not None:
                self.metrics['qualified_leads_total'] += 1
            return 'Lead cualificado. Notificando a comercial.', 'qualified'
        if name == 'escalate_human':
            reason = args.get('reason', 'unknown')
            lead = self._persist_handoff_lead(phone, reason)
            try:
                self._run_async(self.notifier.notify_handoff(lead, reason=reason))
            except Exception:
                # notification failure must not block the user reply
                pass
            if self.metrics is not None:
                self.metrics['handoffs_total'] += 1
            return 'Notificando a un asesor.', 'escalated'
        if name == 'faq_lookup':
            text = handle_faq_lookup(**args)
            return text, None
        return f'Herramienta desconocida: {name}', None

    @staticmethod
    def _run_async(coro) -> None:
        """Run an async coroutine from sync code with a fresh event loop."""
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(coro)
        finally:
            loop.close()

    def _persist_qualified_lead(self, phone, qr) -> Lead:
        lead = Lead(
            full_name=qr.full_name,
            email='',
            phone=phone,
            service_interest=qr.service_interest,
            project_brief='Cualificado via WhatsApp.',
            source='whatsapp',
            whatsapp_phone=phone,
            qualification_status='qualified',
            company_size=qr.company_size,
            requires_human=False,
            first_contact_at=_utcnow(),
        )
        with self.session_factory() as db:
            db.add(lead)
            db.commit()
            db.refresh(lead)
        return lead

    def _persist_handoff_lead(self, phone, reason) -> Lead:
        lead = Lead(
            full_name='',
            email='',
            phone=phone,
            service_interest='',
            project_brief=f'Handoff solicitado: {reason}',
            source='whatsapp',
            whatsapp_phone=phone,
            qualification_status='escalated',
            requires_human=True,
            first_contact_at=_utcnow(),
        )
        with self.session_factory() as db:
            db.add(lead)
            db.commit()
            db.refresh(lead)
        return lead
