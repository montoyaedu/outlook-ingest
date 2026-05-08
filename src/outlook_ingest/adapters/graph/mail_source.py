"""Microsoft Graph adapter implementing :class:`MailSource`.

We talk to Graph through a thin ``httpx.AsyncClient`` rather than the heavy
``msgraph-sdk`` because:

* the surface we use is tiny (list messages, get .eml content, list/get
  attachments, mark-as-read);
* keeping httpx makes mocking with ``respx`` trivial in tests;
* the same client is reused later by the webhook validation handler.

Authentication uses ``DefaultAzureCredential`` so the same code works with:

* ``AZURE_CLIENT_SECRET`` (local dev / CI),
* ``ManagedIdentityCredential`` (Azure-hosted),
* ``AzureCliCredential`` (developers running ``az login``).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

import httpx
from azure.core.credentials_async import AsyncTokenCredential
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from outlook_ingest.config import GraphSettings
from outlook_ingest.domain.models import Attachment, EmailAddress, MailMessage
from outlook_ingest.logging_config import get_logger

_GRAPH_SCOPE = "https://graph.microsoft.com/.default"
_GRAPH_BASE = "https://graph.microsoft.com/v1.0"

_log = get_logger(__name__)


class GraphMailSource:
    """Polling-mode Graph adapter. Webhook handling lives in the function app."""

    def __init__(
        self,
        settings: GraphSettings,
        credential: AsyncTokenCredential,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._credential = credential
        self._http = http or httpx.AsyncClient(base_url=_GRAPH_BASE, timeout=30.0)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def fetch_unread(self, *, limit: int) -> AsyncIterator[MailMessage]:
        token = await self._credential.get_token(_GRAPH_SCOPE)
        headers = {"Authorization": f"Bearer {token.token}"}

        path = f"/users/{self._settings.mailbox_user_id}/mailFolders/{self._settings.mailbox_folder}/messages"
        params: dict[str, Any] = {
            "$top": min(limit, self._settings.page_size),
            "$filter": "isRead eq false",
            "$select": "id,internetMessageId,subject,from,toRecipients,ccRecipients,bccRecipients,receivedDateTime,hasAttachments",
            "$orderby": "receivedDateTime asc",
        }

        response = await self._get_with_retry(path, headers=headers, params=params)
        items: list[dict[str, Any]] = response.json().get("value", [])

        for item in items:
            yield await self._hydrate_message(item, headers=headers)

    async def acknowledge(self, message_id: str) -> None:
        token = await self._credential.get_token(_GRAPH_SCOPE)
        headers = {"Authorization": f"Bearer {token.token}"}
        path = f"/users/{self._settings.mailbox_user_id}/messages/{message_id}"
        resp = await self._http.patch(path, headers=headers, json={"isRead": True})
        resp.raise_for_status()
        _log.info("graph.message.acknowledged", message_id=message_id)

    async def _hydrate_message(
        self,
        item: dict[str, Any],
        *,
        headers: dict[str, str],
    ) -> MailMessage:
        message_id = item["id"]

        raw_eml = await self._fetch_raw_eml(message_id, headers=headers)
        attachments: tuple[Attachment, ...] = ()
        if item.get("hasAttachments"):
            attachments = await self._fetch_attachments(message_id, headers=headers)

        return MailMessage(
            message_id=message_id,
            internet_message_id=item["internetMessageId"],
            subject=item.get("subject") or "",
            sender=_to_address(item["from"]["emailAddress"]),
            recipients=tuple(_to_address(r["emailAddress"]) for r in item.get("toRecipients", [])),
            cc_recipients=tuple(_to_address(r["emailAddress"]) for r in item.get("ccRecipients", [])),
            bcc_recipients=tuple(_to_address(r["emailAddress"]) for r in item.get("bccRecipients", [])),
            received_at=datetime.fromisoformat(item["receivedDateTime"].replace("Z", "+00:00")),
            raw_eml=raw_eml,
            attachments=attachments,
        )

    async def _fetch_raw_eml(self, message_id: str, *, headers: dict[str, str]) -> bytes:
        path = f"/users/{self._settings.mailbox_user_id}/messages/{message_id}/$value"
        resp = await self._get_with_retry(path, headers=headers)
        return resp.content

    async def _fetch_attachments(
        self, message_id: str, *, headers: dict[str, str]
    ) -> tuple[Attachment, ...]:
        path = f"/users/{self._settings.mailbox_user_id}/messages/{message_id}/attachments"
        resp = await self._get_with_retry(path, headers=headers)
        items = resp.json().get("value", [])
        out: list[Attachment] = []
        for raw in items:
            if raw.get("@odata.type") != "#microsoft.graph.fileAttachment":
                # Skip itemAttachment / referenceAttachment types — out of scope for ingestion.
                continue
            out.append(
                Attachment(
                    attachment_id=raw["id"],
                    name=raw["name"],
                    content_type=raw.get("contentType") or "application/octet-stream",
                    size_bytes=raw.get("size", 0),
                    content=_decode_b64(raw["contentBytes"]),
                )
            )
        return tuple(out)

    async def _get_with_retry(
        self,
        path: str,
        *,
        headers: dict[str, str],
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(5),
            wait=wait_exponential(multiplier=0.5, max=8),
            retry=retry_if_exception_type((httpx.TransportError, httpx.HTTPStatusError)),
            reraise=True,
        ):
            with attempt:
                resp = await self._http.get(path, headers=headers, params=params)
                if resp.status_code == 429 or resp.status_code >= 500:
                    resp.raise_for_status()
                resp.raise_for_status()
                return resp
        raise RuntimeError("unreachable: tenacity reraise=True will surface the last error")


def _to_address(payload: dict[str, Any]) -> EmailAddress:
    return EmailAddress(address=payload["address"], name=payload.get("name"))


def _decode_b64(payload: str) -> bytes:
    import base64

    return base64.b64decode(payload)
