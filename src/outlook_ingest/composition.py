"""Object graph wiring (poor-man's DI container).

Kept out of the coverage target — it is exercised end-to-end by the function
app and integration tests, but unit-testing the composition root adds noise
without value.
"""

from __future__ import annotations

from azure.identity.aio import DefaultAzureCredential

from outlook_ingest.adapters.blob import AzureBlobStore
from outlook_ingest.adapters.graph import GraphMailSource
from outlook_ingest.adapters.idempotency import (
    InMemoryIdempotencyStore,
    TableIdempotencyStore,
)
from outlook_ingest.application import IngestMailbox
from outlook_ingest.config import Settings
from outlook_ingest.domain.ports import IdempotencyStore


def build_use_case(settings: Settings) -> IngestMailbox:
    credential = DefaultAzureCredential()

    mail_source = GraphMailSource(settings.graph, credential=credential)
    blob_store = AzureBlobStore(settings.storage, credential=credential)

    from outlook_ingest.adapters.servicebus import ServiceBusEventPublisher

    publisher = ServiceBusEventPublisher(settings.servicebus, credential=credential)

    idempotency: IdempotencyStore
    if settings.idempotency.table_name:
        idempotency = TableIdempotencyStore(
            settings.storage, settings.idempotency, credential=credential
        )
    else:
        idempotency = InMemoryIdempotencyStore()

    return IngestMailbox(
        mail_source=mail_source,
        blob_store=blob_store,
        publisher=publisher,
        idempotency=idempotency,
        app_settings=settings.app,
    )
