"""Use case: ingest unread mail and dispatch events.

Flow per message:

1. **Idempotency check** — drop if ``message_id`` already processed.
2. **Persist raw .eml** to blob (source of truth).
3. **Persist attachments** to blob.
4. **Mark idempotency** so a retry of step 5+ never duplicates the blob writes.
5. **Publish event** with pointers (URIs only).
6. **Acknowledge upstream** (mark-as-read in Graph) — last so any earlier
   failure leaves the message visible to the next poll.

This ordering is what makes the pipeline retry-safe end-to-end. If any step
after (4) fails, the next poll will re-fetch the message but the idempotency
store short-circuits the duplicate publish.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4

from outlook_ingest.config import AppSettings
from outlook_ingest.domain.events import (
    AttachmentRef,
    CorrelationMetadata,
    EmailIngestedEvent,
    EmailRecipient,
)
from outlook_ingest.domain.models import MailMessage
from outlook_ingest.domain.ports import BlobStore, EventPublisher, IdempotencyStore, MailSource
from outlook_ingest.logging_config import bind_correlation_id, get_logger

_log = get_logger(__name__)


@dataclass(slots=True)
class IngestionResult:
    """Per-poll summary, useful for tests and logs."""

    fetched: int = 0
    ingested: int = 0
    duplicates: int = 0
    failures: int = 0
    failed_message_ids: list[str] = field(default_factory=list)


@dataclass(slots=True)
class IngestMailbox:
    mail_source: MailSource
    blob_store: BlobStore
    publisher: EventPublisher
    idempotency: IdempotencyStore
    app_settings: AppSettings

    async def execute(self, *, limit: int = 50) -> IngestionResult:
        result = IngestionResult()

        async for message in self.mail_source.fetch_unread(limit=limit):
            result.fetched += 1
            correlation_id = str(uuid4())
            bind_correlation_id(correlation_id)
            log = _log.bind(
                message_id=message.message_id,
                internet_message_id=message.internet_message_id,
                correlation_id=correlation_id,
            )

            try:
                if await self.idempotency.is_processed(message.message_id):
                    log.info("ingestion.skip.duplicate")
                    result.duplicates += 1
                    await self.mail_source.acknowledge(message.message_id)
                    continue

                event = await self._ingest_one(message, correlation_id=correlation_id)
                await self.publisher.publish(event)
                await self.mail_source.acknowledge(message.message_id)

                log.info("ingestion.complete", event_id=str(event.event_id))
                result.ingested += 1

            except Exception:
                log.exception("ingestion.failed")
                result.failures += 1
                result.failed_message_ids.append(message.message_id)

        bind_correlation_id(None)
        return result

    async def _ingest_one(
        self, message: MailMessage, *, correlation_id: str
    ) -> EmailIngestedEvent:
        raw_uri = await self.blob_store.put_raw_email(
            message_id=message.message_id, raw_eml=message.raw_eml
        )

        attachment_refs: list[AttachmentRef] = []
        for attachment in message.attachments:
            uri = await self.blob_store.put_attachment(
                message_id=message.message_id, attachment=attachment
            )
            attachment_refs.append(
                AttachmentRef(
                    name=attachment.name,
                    content_type=attachment.content_type,
                    size_bytes=attachment.size_bytes,
                    blob_uri=uri,  # type: ignore[arg-type]
                )
            )

        await self.idempotency.mark_processed(message.message_id, blob_uri=raw_uri)

        return EmailIngestedEvent(
            event_type=self.app_settings.event_type,  # type: ignore[arg-type]
            event_version=self.app_settings.event_version,
            message_id=message.message_id,
            internet_message_id=message.internet_message_id,
            subject=message.subject,
            sender=EmailRecipient(address=message.sender.address, name=message.sender.name),
            recipients=tuple(
                EmailRecipient(address=r.address, name=r.name) for r in message.recipients
            ),
            cc_recipients=tuple(
                EmailRecipient(address=r.address, name=r.name) for r in message.cc_recipients
            ),
            received_at=message.received_at,
            blob_uri=raw_uri,  # type: ignore[arg-type]
            attachment_uris=tuple(attachment_refs),
            has_attachments=message.has_attachments,
            correlation=CorrelationMetadata(
                correlation_id=correlation_id, source=self.app_settings.service_name
            ),
        )
