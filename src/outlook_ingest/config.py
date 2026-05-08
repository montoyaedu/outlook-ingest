"""Environment-driven configuration.

The service is fully stateless and 12-factor — every knob is read from the
process environment via ``pydantic-settings``. Splitting settings into focused
sub-models (Graph / Storage / ServiceBus / App) keeps adapters from depending
on the whole config object.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = ".env"


class GraphSettings(BaseSettings):
    """Microsoft Graph / Entra ID app registration settings."""

    model_config = SettingsConfigDict(env_prefix="GRAPH_", env_file=_ENV_FILE, extra="ignore")

    tenant_id: str
    client_id: str
    client_secret: SecretStr | None = None
    mailbox_user_id: str
    mailbox_folder: str = "Inbox"
    page_size: int = Field(default=25, ge=1, le=999)


class StorageSettings(BaseSettings):
    """Azure Blob Storage settings — raw .eml + attachments live here."""

    model_config = SettingsConfigDict(env_prefix="AZURE_STORAGE_", env_file=_ENV_FILE, extra="ignore")

    account: str
    container_raw: str = "raw-emails"
    container_attachments: str = "attachments"
    connection_string: SecretStr | None = None


class ServiceBusSettings(BaseSettings):
    """Azure Service Bus settings — outbound dispatch queue."""

    model_config = SettingsConfigDict(env_prefix="SERVICEBUS_", env_file=_ENV_FILE, extra="ignore")

    namespace: str
    queue: str = "outlook.email.ingested"
    connection_string: SecretStr | None = None


class IdempotencySettings(BaseSettings):
    """Optional table-based idempotency store. When absent we fall back to blob naming."""

    model_config = SettingsConfigDict(env_prefix="IDEMPOTENCY_", env_file=_ENV_FILE, extra="ignore")

    table_name: str | None = None


class AppSettings(BaseSettings):
    """Cross-cutting application settings."""

    model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")

    log_level: str = Field(default="INFO")
    event_version: int = Field(default=1, ge=1)
    event_type: str = "outlook.email.ingested"
    service_name: str = "outlook-ingest"
    poll_schedule: str = "0 */5 * * * *"


class Settings(BaseSettings):
    """Top-level settings aggregator. Load via :func:`get_settings`."""

    model_config = SettingsConfigDict(env_file=_ENV_FILE, extra="ignore")

    graph: GraphSettings = Field(default_factory=GraphSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    servicebus: ServiceBusSettings = Field(default_factory=ServiceBusSettings)
    idempotency: IdempotencySettings = Field(default_factory=IdempotencySettings)
    app: AppSettings = Field(default_factory=AppSettings)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return process-wide settings. Cached because env vars are immutable per process."""
    return Settings()
