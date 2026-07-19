from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, ConfigDict
from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


ServiceInterest = Literal[
    'software-gestion',
    'ia-automatizacion',
    'analitica-datos',
    'cloud-comunicaciones',
    'desarrollo-web-seo',
]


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


class SMTPFailure(Exception):
    """Raised when notification delivery fails after persistence."""
