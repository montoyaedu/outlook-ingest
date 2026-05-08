"""Azure Service Bus publisher implementing :class:`EventPublisher`.

Events are sent as JSON with rich application properties so subscribers can
filter at the broker without deserializing the body. Dead-lettering is handled
by the queue itself (configured in Bicep) — this publisher only needs to make
sure that retryable failures actually retry.
"""

from __future__ import annotations

from azure.core.credentials_async import AsyncTokenCredential
from azure.servicebus import ServiceBusMessage
from azure.servicebus.aio import ServiceBusClient
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from outlook_ingest.config import ServiceBusSettings
from outlook_ingest.domain.events import EmailIngestedEvent
from outlook_ingest.logging_config import get_logger

_log = get_logger(__name__)


class ServiceBusEventPublisher:
    def __init__(
        self,
        settings: ServiceBusSettings,
        credential: AsyncTokenCredential | None = None,
        *,
        client: ServiceBusClient | None = None,
    ) -> None:
        self._settings = settings
        if client is not None:
            self._client = client
        elif settings.connection_string is not None:
            self._client = ServiceBusClient.from_connection_string(
                settings.connection_string.get_secret_value()
            )
        else:
            if credential is None:
                raise ValueError(
                    "ServiceBusEventPublisher needs either a credential or a connection string."
                )
            self._client = ServiceBusClient(
                fully_qualified_namespace=f"{settings.namespace}.servicebus.windows.net",
                credential=credential,
            )

    async def aclose(self) -> None:
        await self._client.close()

    async def publish(self, event: EmailIngestedEvent) -> None:
        body = event.model_dump_json().encode("utf-8")
        message = ServiceBusMessage(
            body=body,
            content_type="application/json",
            message_id=str(event.event_id),
            correlation_id=event.correlation.correlation_id,
            subject=event.event_type,
            application_properties={
                "event_type": event.event_type,
                "event_version": event.event_version,
                "internet_message_id": event.internet_message_id,
                "has_attachments": event.has_attachments,
            },
        )

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(5),
            wait=wait_exponential(multiplier=0.5, max=10),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        ):
            with attempt:
                async with self._client.get_queue_sender(self._settings.queue) as sender:
                    await sender.send_messages(message)

        _log.info(
            "servicebus.event.published",
            event_id=str(event.event_id),
            event_type=event.event_type,
            message_id=event.message_id,
            queue=self._settings.queue,
        )
