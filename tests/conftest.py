"""Shared pytest fixtures.

We never set real environment variables in tests — every test uses an explicit
``Settings`` instance built via the factory below so we can stay deterministic.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest

from outlook_ingest.config import (
    AppSettings,
    GraphSettings,
    IdempotencySettings,
    ServiceBusSettings,
    Settings,
    StorageSettings,
)
from outlook_ingest.domain.models import Attachment, EmailAddress, MailMessage


@pytest.fixture(autouse=True)
def _isolate_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Strip any leaked env vars so tests are reproducible regardless of host."""
    for key in list(os.environ):
        if key.startswith(("GRAPH_", "AZURE_STORAGE_", "SERVICEBUS_", "IDEMPOTENCY_")):
            monkeypatch.delenv(key, raising=False)
    yield


@pytest.fixture
def app_settings() -> AppSettings:
    return AppSettings(
        log_level="INFO",
        event_version=1,
        event_type="outlook.email.ingested",
        service_name="outlook-ingest-test",
        poll_schedule="0 */5 * * * *",
    )


@pytest.fixture
def settings() -> Settings:
    """A complete Settings tree usable from any layer."""
    return Settings(
        graph=GraphSettings(
            tenant_id="tenant",
            client_id="client",
            client_secret=None,
            mailbox_user_id="user@example.com",
            mailbox_folder="Inbox",
            page_size=10,
        ),
        storage=StorageSettings(
            account="acct",
            container_raw="raw-emails",
            container_attachments="attachments",
        ),
        servicebus=ServiceBusSettings(namespace="bus", queue="outlook.email.ingested"),
        idempotency=IdempotencySettings(table_name=None),
        app=AppSettings(),
    )


@pytest.fixture
def sample_attachment() -> Attachment:
    return Attachment(
        attachment_id="att-1",
        name="report.pdf",
        content_type="application/pdf",
        size_bytes=11,
        content=b"%PDF-binary",
    )


@pytest.fixture
def sample_message(sample_attachment: Attachment) -> MailMessage:
    return MailMessage(
        message_id="AAMkAG=...001",
        internet_message_id="<abc@example.com>",
        subject="Test subject",
        sender=EmailAddress(address="alice@example.com", name="Alice"),
        recipients=(EmailAddress(address="bob@example.com", name="Bob"),),
        cc_recipients=(),
        bcc_recipients=(),
        received_at=datetime(2026, 5, 8, 12, 0, 0, tzinfo=UTC),
        raw_eml=b"Subject: Test subject\r\n\r\nbody",
        attachments=(sample_attachment,),
    )


@pytest.fixture
def sample_message_no_attachments() -> MailMessage:
    return MailMessage(
        message_id="AAMkAG=...002",
        internet_message_id="<def@example.com>",
        subject="Plain message",
        sender=EmailAddress(address="alice@example.com", name="Alice"),
        recipients=(EmailAddress(address="bob@example.com", name="Bob"),),
        received_at=datetime(2026, 5, 8, 12, 5, 0, tzinfo=UTC),
        raw_eml=b"Subject: Plain message\r\n\r\nbody",
        attachments=(),
    )


class _AsyncList:
    """Wrap a list to behave like an async iterator."""

    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def __aiter__(self) -> "_AsyncList":
        return self

    async def __anext__(self) -> Any:
        if not self._items:
            raise StopAsyncIteration
        return self._items.pop(0)


@pytest.fixture
def async_list_factory() -> type[_AsyncList]:
    return _AsyncList
