"""Azure Blob Storage adapter — the source of truth for ingested email content.

Layout (deterministic by ``message_id`` so re-ingestion is idempotent):

::

    {container_raw}/{yyyy}/{mm}/{dd}/{message_id}.eml
    {container_attachments}/{message_id}/{attachment_id}/{name}

Object naming intentionally mirrors a date-partitioned data lake — useful for
later batch tooling (replay, archival, GDPR purges) without scanning the whole
container.
"""

from __future__ import annotations

from datetime import UTC, datetime

from azure.core.credentials_async import AsyncTokenCredential
from azure.storage.blob.aio import BlobServiceClient

from outlook_ingest.config import StorageSettings
from outlook_ingest.domain.models import Attachment
from outlook_ingest.logging_config import get_logger

_log = get_logger(__name__)


class AzureBlobStore:
    """Async blob adapter. Always upserts — repeats are safe (overwrite=True)."""

    def __init__(
        self,
        settings: StorageSettings,
        credential: AsyncTokenCredential | None = None,
        *,
        client: BlobServiceClient | None = None,
    ) -> None:
        self._settings = settings
        if client is not None:
            self._client = client
        elif settings.connection_string is not None:
            self._client = BlobServiceClient.from_connection_string(
                settings.connection_string.get_secret_value()
            )
        else:
            if credential is None:
                raise ValueError(
                    "AzureBlobStore needs either a credential or a connection string."
                )
            self._client = BlobServiceClient(
                account_url=f"https://{settings.account}.blob.core.windows.net",
                credential=credential,
            )

    async def aclose(self) -> None:
        await self._client.close()

    async def put_raw_email(self, *, message_id: str, raw_eml: bytes) -> str:
        blob_path = _raw_blob_path(message_id)
        client = self._client.get_blob_client(self._settings.container_raw, blob_path)
        await client.upload_blob(
            raw_eml,
            overwrite=True,
            content_type="message/rfc822",
            metadata={"message_id": message_id},
        )
        _log.info(
            "blob.raw_email.stored",
            message_id=message_id,
            container=self._settings.container_raw,
            blob_path=blob_path,
            size_bytes=len(raw_eml),
        )
        return _blob_uri(self._settings.account, self._settings.container_raw, blob_path)

    async def put_attachment(self, *, message_id: str, attachment: Attachment) -> str:
        blob_path = _attachment_blob_path(message_id, attachment)
        client = self._client.get_blob_client(self._settings.container_attachments, blob_path)
        await client.upload_blob(
            attachment.content,
            overwrite=True,
            content_type=attachment.content_type,
            metadata={
                "message_id": message_id,
                "attachment_id": attachment.attachment_id,
                "original_name": attachment.name,
            },
        )
        _log.info(
            "blob.attachment.stored",
            message_id=message_id,
            attachment_id=attachment.attachment_id,
            container=self._settings.container_attachments,
            blob_path=blob_path,
            size_bytes=attachment.size_bytes,
        )
        return _blob_uri(self._settings.account, self._settings.container_attachments, blob_path)


def _raw_blob_path(message_id: str) -> str:
    today = datetime.now(UTC)
    return f"{today:%Y/%m/%d}/{message_id}.eml"


def _attachment_blob_path(message_id: str, attachment: Attachment) -> str:
    safe_name = attachment.name.replace("/", "_").replace("\\", "_")
    return f"{message_id}/{attachment.attachment_id}/{safe_name}"


def _blob_uri(account: str, container: str, path: str) -> str:
    return f"https://{account}.blob.core.windows.net/{container}/{path}"
