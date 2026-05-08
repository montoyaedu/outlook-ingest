"""Event-driven Outlook ingestion service.

Public surface is intentionally small — the entry points are the Azure Functions
defined under `functions/` and the use cases under `outlook_ingest.application`.
"""

from outlook_ingest._version import __version__

__all__ = ["__version__"]
