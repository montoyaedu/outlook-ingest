"""Domain event contract tests.

These tests pin the wire format. Failing one of them means we have made a
breaking change to the queue schema and MUST bump ``event_version``.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID

from outlook_ingest.domain.events import (
    AttachmentRef,
    CorrelationMetadata,
    EmailIngestedEvent,
    EmailRecipient,
)


def _build_event() -> EmailIngestedEvent:
    return EmailIngestedEvent(
        event_id=UUID("11111111-1111-1111-1111-111111111111"),
        event_version=1,
        occurred_at=datetime(2026, 5, 8, 12, 0, 0, tzinfo=UTC),
        message_id="msg-1",
        internet_message_id="<abc@example.com>",
        subject="hi",
        sender=EmailRecipient(address="alice@example.com", name="Alice"),
        recipients=(EmailRecipient(address="bob@example.com"),),
        cc_recipients=(),
        received_at=datetime(2026, 5, 8, 11, 59, 0, tzinfo=UTC),
        blob_uri="https://acct.blob.core.windows.net/raw-emails/2026/05/08/msg-1.eml",  # type: ignore[arg-type]
        attachment_uris=(
            AttachmentRef(
                name="x.pdf",
                content_type="application/pdf",
                size_bytes=10,
                blob_uri="https://acct.blob.core.windows.net/attachments/msg-1/att-1/x.pdf",  # type: ignore[arg-type]
            ),
        ),
        has_attachments=True,
        correlation=CorrelationMetadata(correlation_id="cid-1"),
    )


def test_event_serializes_with_required_fields() -> None:
    event = _build_event()
    body = json.loads(event.model_dump_json())

    expected_keys = {
        "event_id",
        "event_type",
        "event_version",
        "occurred_at",
        "message_id",
        "internet_message_id",
        "subject",
        "sender",
        "recipients",
        "cc_recipients",
        "received_at",
        "blob_uri",
        "attachment_uris",
        "has_attachments",
        "correlation",
    }
    assert expected_keys.issubset(body.keys())
    assert body["event_type"] == "outlook.email.ingested"
    assert body["event_version"] == 1
    assert body["has_attachments"] is True
    assert body["correlation"]["correlation_id"] == "cid-1"


def test_event_is_frozen() -> None:
    event = _build_event()
    try:
        event.subject = "mutated"  # type: ignore[misc]
    except Exception:
        return
    raise AssertionError("EmailIngestedEvent should be frozen / immutable")


def test_event_default_event_id_is_unique() -> None:
    a = EmailIngestedEvent(
        message_id="m",
        internet_message_id="<a>",
        subject="s",
        sender=EmailRecipient(address="a@b.com"),
        recipients=(EmailRecipient(address="c@d.com"),),
        received_at=datetime(2026, 5, 8, tzinfo=UTC),
        blob_uri="https://x/y",  # type: ignore[arg-type]
        has_attachments=False,
        correlation=CorrelationMetadata(correlation_id="c"),
    )
    b = EmailIngestedEvent(
        message_id="m",
        internet_message_id="<a>",
        subject="s",
        sender=EmailRecipient(address="a@b.com"),
        recipients=(EmailRecipient(address="c@d.com"),),
        received_at=datetime(2026, 5, 8, tzinfo=UTC),
        blob_uri="https://x/y",  # type: ignore[arg-type]
        has_attachments=False,
        correlation=CorrelationMetadata(correlation_id="c"),
    )
    assert a.event_id != b.event_id
