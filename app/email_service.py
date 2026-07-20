from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Lead, SMTPFailure


class EmailSender:
    """Base interface — replaced in tests."""

    def send_notifications(self, lead: Lead) -> None:  # pragma: no cover
        raise NotImplementedError

    def send_internal_only(self, lead: Lead) -> None:  # pragma: no cover
        """Send only the internal/sales notification (no prospect confirmation).

        Used when the prospect's email is unknown (e.g. WhatsApp leads).
        """
        raise NotImplementedError


class InMemoryEmailSender(EmailSender):
    def __init__(self) -> None:
        self.messages: list[dict] = []
        self.fail = False

    @property
    def leads(self) -> list[Lead]:
        return [m['lead'] for m in self.messages]

    @property
    def recipients(self) -> list[str]:
        return [m['to'] for m in self.messages]

    @property
    def subjects(self) -> list[str]:
        return [m['subject'] for m in self.messages]

    @property
    def bodies(self) -> list[str]:
        return [m['body'] for m in self.messages]

    def send_notifications(self, lead: Lead) -> None:
        if self.fail:
            raise SMTPFailure('configured to fail')
        self.messages.append({
            'kind': 'internal',
            'to': getattr(self, '_sales_inbox', 'comercial@nyoholding.com'),
            'subject': f'[Lead] {lead.full_name} — {lead.service_interest}',
            'body': lead.project_brief,
            'lead': lead,
        })
        self.messages.append({
            'kind': 'confirmation',
            'to': lead.email,
            'subject': 'Hemos recibido su solicitud — N&O Holding',
            'body': lead.project_brief,
            'lead': lead,
        })
        lead.internal_notified = True
        lead.prospect_confirmed = True

    def send_internal_only(self, lead: Lead) -> None:
        if self.fail:
            raise SMTPFailure('configured to fail')
        self.messages.append({
            'kind': 'internal',
            'to': getattr(self, '_sales_inbox', 'comercial@nyoholding.com'),
            'subject': f'[Lead] {lead.full_name} — {lead.service_interest}',
            'body': lead.project_brief,
            'lead': lead,
        })
        lead.internal_notified = True


class SMTPEmailSender(EmailSender):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send_notifications(self, lead: Lead) -> None:
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        failures = []
        for message in (self._internal_message(lead), self._confirmation_message(lead)):
            try:
                msg = MIMEMultipart('alternative')
                msg['Subject'] = message['subject']
                msg['From'] = self.settings.smtp_from
                msg['To'] = message['to']
                msg.attach(MIMEText(message['body'], 'plain', 'utf-8'))

                with smtplib.SMTP(
                    self.settings.smtp_host,
                    self.settings.smtp_port,
                    timeout=15,
                ) as server:
                    if self.settings.smtp_use_tls:
                        server.starttls()
                    if self.settings.smtp_user:
                        server.login(self.settings.smtp_user, self.settings.smtp_password)
                    server.sendmail(self.settings.smtp_from, [message['to']], msg.as_string())
            except Exception as exc:  # pragma: no cover - network
                failures.append(str(exc))

        if failures:
            raise SMTPFailure('; '.join(failures))

        lead.internal_notified = True
        lead.prospect_confirmed = True

    def send_internal_only(self, lead: Lead) -> None:
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        message = self._internal_message(lead)
        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = message['subject']
            msg['From'] = self.settings.smtp_from
            msg['To'] = message['to']
            msg.attach(MIMEText(message['body'], 'plain', 'utf-8'))

            with smtplib.SMTP(
                self.settings.smtp_host,
                self.settings.smtp_port,
                timeout=15,
            ) as server:
                if self.settings.smtp_use_tls:
                    server.starttls()
                if self.settings.smtp_user:
                    server.login(self.settings.smtp_user, self.settings.smtp_password)
                server.sendmail(self.settings.smtp_from, [message['to']], msg.as_string())
        except Exception as exc:  # pragma: no cover - network
            raise SMTPFailure(str(exc))

        lead.internal_notified = True

    def _internal_message(self, lead: Lead) -> dict:
        return {
            'to': self.settings.sales_inbox,
            'subject': f'[Lead] {lead.full_name} — {lead.service_interest}',
            'body': (
                f'Nuevo lead recibido.\n\n'
                f'Nombre: {lead.full_name}\n'
                f'Email: {lead.email}\n'
                f'Teléfono: {lead.phone}\n'
                f'Servicio: {lead.service_interest}\n\n'
                f'Perfil del proyecto:\n{lead.project_brief}\n'
            ),
        }

    def _confirmation_message(self, lead: Lead) -> dict:
        return {
            'to': lead.email,
            'subject': 'Hemos recibido su solicitud — N&O Holding',
            'body': (
                f'Hola {lead.full_name},\n\n'
                f'Hemos recibido su solicitud sobre "{lead.service_interest}". '
                f'Un ingeniero de consultoría de N&O Holding se contactará con usted '
                f'en menos de 24 horas hábiles.\n\n'
                f'— Equipo N&O Holding\n'
            ),
        }
