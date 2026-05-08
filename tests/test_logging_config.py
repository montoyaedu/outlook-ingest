from __future__ import annotations

from outlook_ingest.logging_config import (
    bind_correlation_id,
    configure_logging,
    current_correlation_id,
    get_logger,
)


def test_correlation_id_round_trip() -> None:
    bind_correlation_id("cid-xyz")
    assert current_correlation_id() == "cid-xyz"
    bind_correlation_id(None)
    assert current_correlation_id() is None


def test_configure_logging_is_idempotent() -> None:
    configure_logging(level="DEBUG", service_name="svc")
    configure_logging(level="INFO", service_name="svc")
    log = get_logger("test")
    # Should not raise.
    log.info("hello", k="v")
