"""End-to-end use case tests with in-memory fakes for every port."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import pytest

from outlook_ingest.adapters.idempotency import InMemoryIdempotencyStore
from outlook_ingest.application import IngestMailbox
from outlook_ingest.config import AppSettings
from outlook_ingest.domain.events import EmailIngestedEvent
from outlook_ingest.domain.models import Attachment, MailMessage


# ----- fakes ---------------------------------------------------------------


@dataclass
class FakeMailSource:
    messages: list[MailMessage]
    acknowledged: list[str] = field(default_factory=list)

    async def fetch_unread(self, *, limit: int) -> AsyncIterator[MailMessage]:
        for m in list(self.messages)[:limit]:
            yield m

    async def acknowledge(self, message_id: str) -> None:
        self.acknowledged.append(message_id)


@dataclass
class FakeBlobStore:
    raw: dict[str, bytes] = field(default_factory=dict)
    attachments: dict[str, list[Attachment]] = field(default_factory=dict)

    async def put_raw_email(self, *, message_id: str, raw_eml: bytes) -> str:
        self.raw[message_id] = raw_eml
        return f"https://acct.blob.core.windows.net/raw-emails/2026/05/08/{message_id}.eml"

    async def put_attachment(self, *, message_id: str, attachment: Attachment) -> str:
        self.attachments.setdefault(message_id, []).append(attachment)
        return (
            "https://acct.blob.core.windows.net/attachments/"
            f"{message_id}/{attachment.attachment_id}/{attachment.name}"
        )


@dataclass
class FakePublisher:
    published: list[EmailIngestedEvent] = field(default_factory=list)
    fail_first_n: int = 0

    async def publish(self, event: EmailIngestedEvent) -> None:
        if self.fail_first_n > 0:
            self.fail_first_n -= 1
            raise RuntimeError("publish boom")
        self.published.append(event)


# ----- tests ---------------------------------------------------------------


@pytest.fixture
def use_case_factory(app_settings: AppSettings) -> Any:
    def _factory(
        messages: list[MailMessage], *, fail_first_n: int = 0
    ) -> tuple[IngestMailbox, FakeMailSource, FakeBlobStore, FakePublisher, InMemoryIdempotencyStore]:
        source = FakeMailSource(messages=list(messages))
        blob = FakeBlobStore()
        pub = FakePublisher(fail_first_n=fail_first_n)
        store = InMemoryIdempotencyStore()
        uc = IngestMailbox(
            mail_source=source,
            blob_store=blob,
            publisher=pub,
            idempotency=store,
            app_settings=app_settings,
        )
        return uc, source, blob, pub, store

    return _factory


async def test_ingests_message_with_attachment(
    use_case_factory: Any, sample_message: MailMessage
) -> None:
    uc, source, blob, pub, store = use_case_factory([sample_message])

    result = await uc.execute(limit=10)

    assert result.fetched == 1
    assert result.ingested == 1
    assert result.duplicates == 0
    assert result.failures == 0

    assert sample_message.message_id in blob.raw
    assert len(blob.attachments[sample_message.message_id]) == 1
    assert source.acknowledged == [sample_message.message_id]
    assert len(pub.published) == 1
    event = pub.published[0]
    assert event.has_attachments is True
    assert event.message_id == sample_message.message_id
    assert event.subject == sample_message.subject
    assert len(event.attachment_uris) == 1
    assert await store.is_processed(sample_message.message_id) is True


async def test_skips_duplicates(
    use_case_factory: Any, sample_message: MailMessage
) -> None:
    uc, source, _blob, pub, store = use_case_factory([sample_message])
    await store.mark_processed(sample_message.message_id, blob_uri="https://...")

    result = await uc.execute(limit=10)

    assert result.duplicates == 1
    assert result.ingested == 0
    assert pub.published == []
    assert source.acknowledged == [sample_message.message_id]


async def test_records_failure_and_continues(
    use_case_factory: Any,
    sample_message: MailMessage,
    sample_message_no_attachments: MailMessage,
) -> None:
    uc, source, _blob, pub, _store = use_case_factory(
        [sample_message, sample_message_no_attachments], fail_first_n=1
    )

    result = await uc.execute(limit=10)

    assert result.fetched == 2
    assert result.ingested == 1
    assert result.failures == 1
    assert result.failed_message_ids == [sample_message.message_id]
    # second message succeeded, only it was acknowledged
    assert source.acknowledged == [sample_message_no_attachments.message_id]
    assert len(pub.published) == 1
    assert pub.published[0].message_id == sample_message_no_attachments.message_id


async def test_no_messages_yields_empty_result(
    use_case_factory: Any,
) -> None:
    uc, source, _blob, pub, _store = use_case_factory([])
    result = await uc.execute(limit=10)
    assert result.fetched == 0
    assert result.ingested == 0
    assert pub.published == []
    assert source.acknowledged == []


async def test_event_carries_correlation_metadata(
    use_case_factory: Any, sample_message_no_attachments: MailMessage
) -> None:
    uc, _source, _blob, pub, _store = use_case_factory([sample_message_no_attachments])
    await uc.execute(limit=10)
    [event] = pub.published
    assert event.correlation.correlation_id
    assert event.correlation.source == "outlook-ingest-test"
