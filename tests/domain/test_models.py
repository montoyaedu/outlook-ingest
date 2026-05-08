from __future__ import annotations

from datetime import UTC, datetime

from outlook_ingest.domain.models import Attachment, EmailAddress, MailMessage


def test_has_attachments_property() -> None:
    msg_no = MailMessage(
        message_id="m",
        internet_message_id="<a>",
        subject="s",
        sender=EmailAddress(address="a@b.com"),
        recipients=(EmailAddress(address="c@d.com"),),
        received_at=datetime(2026, 5, 8, tzinfo=UTC),
        raw_eml=b"x",
        attachments=(),
    )
    msg_yes = msg_no.model_copy(
        update={
            "attachments": (
                Attachment(
                    attachment_id="1",
                    name="n",
                    content_type="application/pdf",
                    size_bytes=1,
                    content=b"x",
                ),
            )
        }
    )
    assert msg_no.has_attachments is False
    assert msg_yes.has_attachments is True
