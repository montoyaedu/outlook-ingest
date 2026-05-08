"""Hexagonal ports — abstract async protocols implemented by adapters.

Keeping these as ``Protocol`` (not ABCs) lets test doubles be lightweight
``dataclass``-style fakes without inheritance noise.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol, runtime_checkable

from outlook_ingest.domain.events import EmailIngestedEvent
from outlook_ingest.domain.models import Attachment, MailMessage


@runtime_checkable
class MailSource(Protocol):
    """Reads mail from the upstream system (Graph polling or webhook)."""

    async def fetch_unread(self, *, limit: int) -> AsyncIterator[MailMessage]:
        """Yield unread messages from the configured mailbox/folder.

        Implementations are expected to mark messages as read (or otherwise
        advance their cursor) only after the caller acknowledges processing.
        """
        ...

    async def acknowledge(self, message_id: str) -> None:
        """Mark a message as fully processed upstream (e.g. mark-as-read)."""
        ...


@runtime_checkable
class BlobStore(Protocol):
    """Persists raw .eml bodies and attachments — the source of truth."""

    async def put_raw_email(self, *, message_id: str, raw_eml: bytes) -> str:
        """Persist a raw .eml; returns the canonical blob URI."""
        ...

    async def put_attachment(self, *, message_id: str, attachment: Attachment) -> str:
        """Persist an attachment; returns the canonical blob URI."""
        ...


@runtime_checkable
class EventPublisher(Protocol):
    """Publishes immutable events to the dispatch queue."""

    async def publish(self, event: EmailIngestedEvent) -> None: ...


@runtime_checkable
class IdempotencyStore(Protocol):
    """Records whether a given ``message_id`` has been ingested already.

    Implementations must be safe to call from concurrent workers — typically
    backed by a unique-key store or conditional-write semantics.
    """

    async def is_processed(self, message_id: str) -> bool: ...

    async def mark_processed(self, message_id: str, *, blob_uri: str) -> None: ...
