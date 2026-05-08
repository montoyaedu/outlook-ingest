"""Polling entry point glue used by the timer-triggered Azure Function."""

from __future__ import annotations

from outlook_ingest.application.ingest_mailbox import IngestionResult
from outlook_ingest.composition import build_use_case
from outlook_ingest.config import get_settings
from outlook_ingest.logging_config import configure_logging, get_logger


async def run_poll(limit: int | None = None) -> IngestionResult:
    settings = get_settings()
    configure_logging(level=settings.app.log_level, service_name=settings.app.service_name)

    log = get_logger(__name__)
    use_case = build_use_case(settings)

    page_limit = limit or settings.graph.page_size
    log.info("poll.start", limit=page_limit)
    result = await use_case.execute(limit=page_limit)
    log.info(
        "poll.complete",
        fetched=result.fetched,
        ingested=result.ingested,
        duplicates=result.duplicates,
        failures=result.failures,
    )
    return result
