from __future__ import annotations

from app.models import Lead, SMTPFailure
from app.services.whatsapp_client import EvolutionClient
from app.email_service import EmailSender


class Notifier:
    """Sends WhatsApp internal + email notifications on qualification/handoff."""

    def __init__(
        self,
        whatsapp_client: EvolutionClient,
        email_sender: EmailSender,
        sales_inbox: str,
        internal_phone: str,
        customer_handoff_message: str = '',
    ) -> None:
        self.whatsapp = whatsapp_client
        self.email = email_sender
        self.sales_inbox = sales_inbox
        self.internal_phone = internal_phone
        self.customer_handoff_message = customer_handoff_message

    async def notify_qualified(self, lead: Lead) -> None:
        wa = (
            f"🚀 Lead cualificado: {lead.full_name} ({lead.whatsapp_phone})\n"
            f"Servicio: {lead.service_interest}\n"
            f"Tamaño: {lead.company_size or 'n/a'}\n"
            f"Resumen: {lead.project_brief[:200]}"
        )
        await self.whatsapp.send_text(self.internal_phone, wa)
        # Also notify the customer so they know a human will reach out.
        if self.customer_handoff_message and lead.whatsapp_phone:
            await self.whatsapp.send_text(lead.whatsapp_phone, self.customer_handoff_message)
        try:
            if lead.email:
                self.email.send_notifications(lead)
            else:
                # Prospect email unknown (e.g. WhatsApp lead) — only notify internal sales inbox
                self.email.send_internal_only(lead)
        except SMTPFailure:
            # WhatsApp already notified; degrade silently on SMTP failure
            pass

    async def notify_handoff(self, lead: Lead, reason: str) -> None:
        wa = (
            f"🔔 Handoff solicitado ({reason})\n"
            f"Contacto: {lead.whatsapp_phone}\n"
            f"Nombre: {lead.full_name or 'desconocido'}\n"
            f"Servicio: {lead.service_interest or 'sin especificar'}"
        )
        await self.whatsapp.send_text(self.internal_phone, wa)
        # Also notify the customer so they know a human will take over.
        if self.customer_handoff_message and lead.whatsapp_phone:
            await self.whatsapp.send_text(lead.whatsapp_phone, self.customer_handoff_message)
