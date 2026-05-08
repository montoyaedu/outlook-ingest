"""Idempotency stores.

Two implementations ship out of the box:

* :class:`InMemoryIdempotencyStore` — for unit tests and local dev.
* :class:`TableIdempotencyStore` — Azure Table Storage with conditional inserts
  (``InsertEntity`` failing on conflict) which gives us at-least-once → effectively-once
  ingestion across concurrent workers.

Both expose the same async interface defined by :class:`IdempotencyStore`.
"""

from __future__ import annotations

from azure.core.credentials_async import AsyncTokenCredential
from azure.core.exceptions import ResourceExistsError
from azure.data.tables.aio import TableClient

from outlook_ingest.config import IdempotencySettings, StorageSettings
from outlook_ingest.logging_config import get_logger

_log = get_logger(__name__)


class InMemoryIdempotencyStore:
    """Process-local store. Not safe across workers — tests and local-dev only."""

    def __init__(self) -> None:
        self._seen: dict[str, str] = {}

    async def is_processed(self, message_id: str) -> bool:
        return message_id in self._seen

    async def mark_processed(self, message_id: str, *, blob_uri: str) -> None:
        self._seen[message_id] = blob_uri


class TableIdempotencyStore:
    """Azure Table Storage backed idempotency store with conditional inserts."""

    PARTITION_KEY = "outlook-email"

    def __init__(
        self,
        storage: StorageSettings,
        idempotency: IdempotencySettings,
        credential: AsyncTokenCredential | None = None,
        *,
        client: TableClient | None = None,
    ) -> None:
        if idempotency.table_name is None:
            raise ValueError("TableIdempotencyStore requires IDEMPOTENCY_TABLE_NAME.")
        self._table_name = idempotency.table_name

        if client is not None:
            self._client = client
        elif storage.connection_string is not None:
            self._client = TableClient.from_connection_string(
                storage.connection_string.get_secret_value(),
                table_name=idempotency.table_name,
            )
        else:
            if credential is None:
                raise ValueError(
                    "TableIdempotencyStore needs either a credential or a connection string."
                )
            self._client = TableClient(
                endpoint=f"https://{storage.account}.table.core.windows.net",
                table_name=idempotency.table_name,
                credential=credential,
            )

    async def aclose(self) -> None:
        await self._client.close()

    async def is_processed(self, message_id: str) -> bool:
        try:
            await self._client.get_entity(self.PARTITION_KEY, message_id)
        except Exception as exc:  # azure-data-tables raises ResourceNotFoundError
            if exc.__class__.__name__ == "ResourceNotFoundError":
                return False
            raise
        return True

    async def mark_processed(self, message_id: str, *, blob_uri: str) -> None:
        entity = {
            "PartitionKey": self.PARTITION_KEY,
            "RowKey": message_id,
            "blob_uri": blob_uri,
        }
        try:
            await self._client.create_entity(entity)
        except ResourceExistsError:
            _log.info("idempotency.race.detected", message_id=message_id)
