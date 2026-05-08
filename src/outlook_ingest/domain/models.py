"""Domain entities representing an inbound email.

These models are deliberately decoupled from Microsoft Graph response shapes —
adapters are responsible for translation. Keeping the domain free of vendor
types is what makes the polling/webhook split swappable later.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class EmailAddress(BaseModel):
    model_config = ConfigDict(frozen=True)

    address: EmailStr
    name: str | None = None


class Attachment(BaseModel):
    """Attachment metadata + bytes. Bytes are dropped before publishing events."""

    model_config = ConfigDict(frozen=True)

    attachment_id: str
    name: str
    content_type: str
    size_bytes: int = Field(ge=0)
    content: bytes = Field(repr=False)


class MailMessage(BaseModel):
    """The canonical, vendor-neutral email entity used by the ingestion pipeline."""

    model_config = ConfigDict(frozen=True)

    message_id: str
    internet_message_id: str
    subject: str
    sender: EmailAddress
    recipients: tuple[EmailAddress, ...]
    cc_recipients: tuple[EmailAddress, ...] = ()
    bcc_recipients: tuple[EmailAddress, ...] = ()
    received_at: datetime
    raw_eml: bytes = Field(repr=False)
    attachments: tuple[Attachment, ...] = ()

    @property
    def has_attachments(self) -> bool:
        return len(self.attachments) > 0
