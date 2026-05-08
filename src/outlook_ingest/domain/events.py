"""Lightweight, immutable event envelopes published to Service Bus.

Events carry **pointers, not payloads** — binary data lives in Blob Storage and
is referenced by URI. Consumers are independent and version-aware: they pin
``event_version`` and ignore unknown fields.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl

EventType = Literal["outlook.email.ingested"]


class CorrelationMetadata(BaseModel):
    """Operational metadata that lets us trace a single ingestion across systems."""

    model_config = ConfigDict(frozen=True)

    correlation_id: str
    causation_id: str | None = None
    source: str = "outlook-ingest"
    producer_version: str = "0.1.0"


class AttachmentRef(BaseModel):
    """Pointer to an attachment that was off-loaded to Blob Storage."""

    model_config = ConfigDict(frozen=True)

    name: str
    content_type: str
    size_bytes: int = Field(ge=0)
    blob_uri: HttpUrl


class EmailRecipient(BaseModel):
    model_config = ConfigDict(frozen=True)

    address: EmailStr
    name: str | None = None


class EmailIngestedEvent(BaseModel):
    """The single event type produced by this service.

    Fields are append-only. Removing or renaming a field requires bumping
    ``event_version``. See ``docs/queue-schema.md`` for the contract.
    """

    model_config = ConfigDict(frozen=True)

    event_id: UUID = Field(default_factory=uuid4)
    event_type: EventType = "outlook.email.ingested"
    event_version: int = 1
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    message_id: str
    internet_message_id: str
    subject: str
    sender: EmailRecipient
    recipients: tuple[EmailRecipient, ...]
    cc_recipients: tuple[EmailRecipient, ...] = ()
    received_at: datetime

    blob_uri: HttpUrl
    attachment_uris: tuple[AttachmentRef, ...] = ()
    has_attachments: bool

    correlation: CorrelationMetadata
