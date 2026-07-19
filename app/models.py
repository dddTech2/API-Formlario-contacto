from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, ConfigDict
from sqlalchemy import DateTime, ForeignKey, String, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


ServiceInterest = Literal[
    'software-gestion',
    'ia-automatizacion',
    'analitica-datos',
    'cloud-comunicaciones',
    'desarrollo-web-seo',
]

QualificationStatus = Literal['pending', 'qualified', 'escalated']


class LeadRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(..., min_length=7, max_length=32)
    service_interest: ServiceInterest
    project_brief: str = Field(..., min_length=10, max_length=3000)
    website: str = ''


class LeadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    phone: str
    service_interest: str
    project_brief: str
    created_at: datetime
    internal_notified: bool
    prospect_confirmed: bool


class Lead(Base):
    __tablename__ = 'leads'

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(32))
    service_interest: Mapped[str] = mapped_column(String(64))
    project_brief: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    internal_notified: Mapped[bool] = mapped_column(default=False)
    prospect_confirmed: Mapped[bool] = mapped_column(default=False)

    # --- WhatsApp agent columns (nullable for existing web leads) ---
    source: Mapped[str] = mapped_column(String(32), default='website', nullable=True)
    whatsapp_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    qualification_status: Mapped[str] = mapped_column(
        String(16), default='pending', nullable=True,
    )
    company_size: Mapped[str | None] = mapped_column(String(64), nullable=True)
    requires_human: Mapped[bool] = mapped_column(default=False)
    first_contact_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Conversation(Base):
    __tablename__ = 'conversations'

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey('leads.id'), nullable=True)
    current_node: Mapped[str] = mapped_column(String(32), default='triage')
    status: Mapped[str] = mapped_column(String(16), default='active')
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    messages: Mapped[list['Message']] = relationship(
        back_populates='conversation', cascade='all, delete-orphan',
    )


class Message(Base):
    __tablename__ = 'messages'

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey('conversations.id'), index=True,
    )
    role: Mapped[str] = mapped_column(String(16))  # user | assistant | tool
    content: Mapped[str] = mapped_column(Text)
    tool_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    conversation: Mapped['Conversation'] = relationship(back_populates='messages')


class SMTPFailure(Exception):
    """Raised when notification delivery fails after persistence."""
