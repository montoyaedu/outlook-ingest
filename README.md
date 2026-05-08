# outlook-ingest

Event-driven ingestion layer for **Microsoft 365 Outlook → Azure Service Bus**.
The service polls (and is webhook-ready for) a configurable mailbox folder via
Microsoft Graph, persists the raw `.eml` plus attachments to Azure Blob Storage,
and publishes a lightweight immutable event to a Service Bus queue.

This repo is **only the ingestion layer**. AI / NLP / triage / ticketing live
downstream behind queue subscribers.

## At a glance

```
┌────────────────┐   poll/webhook   ┌─────────────────────┐   put     ┌──────────────────┐
│ Microsoft Graph│ ───────────────► │ Azure Functions     │ ────────► │ Blob: .eml + att │
└────────────────┘                  │ (Python 3.12, async)│           └──────────────────┘
                                    │  hexagonal pipeline │   publish ┌──────────────────┐
                                    │                     │ ────────► │ Service Bus queue│
                                    └─────────────────────┘           └──────────────────┘
                                                                              │
                                                                              ▼
                                                                       independent consumers
```

## Repository layout

```
.
├── src/outlook_ingest/         # Hexagonal core (no Azure SDK in domain/)
│   ├── domain/                 # Models, events, ports
│   ├── application/            # IngestMailbox use case, polling orchestration
│   ├── adapters/               # Graph, Blob, Service Bus, Idempotency
│   ├── composition.py          # Object graph wiring
│   ├── config.py               # Pydantic settings (env-driven)
│   └── logging_config.py       # structlog JSON logger + correlation id
├── functions/                  # Azure Functions v2 app
├── tests/                      # Unit tests with port fakes
├── infra/bicep/                # main.bicep + main.bicepparam
├── examples/local_consumer/    # Reference consumer with local checkpoint
├── docs/                       # Architecture, queue schema, replay, deployment
├── Dockerfile                  # Container image for the Functions runtime
└── pyproject.toml
```

## Quick start (local)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev,functions]'
cp .env.example .env                     # then fill in the values
cp functions/local.settings.json.example functions/local.settings.json

# Linters + tests
ruff check .
ruff format --check .
mypy src
pytest

# Run the function host locally (requires Azure Functions Core Tools v4)
cd functions && func start
```

The default flow uses **Azure CLI auth** (`az login`) so you do not need a
client secret for local development. See `docs/local-development.md` for
full details.

## Deploy to Azure

```bash
az group create --name outlook-ingest-rg --location westeurope
az deployment group create \
  --resource-group outlook-ingest-rg \
  --template-file infra/bicep/main.bicep \
  --parameters infra/bicep/main.bicepparam
```

Then publish the function app — see `docs/azure-deployment.md` for the full
walk-through, including how to grant Microsoft Graph **application** permissions
to the Function App's managed identity.

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — hexagonal layout, why
  blob-as-source-of-truth, polling vs webhook trade-offs.
- [`docs/queue-schema.md`](docs/queue-schema.md) — wire format of the
  `outlook.email.ingested` event.
- [`docs/attachments.md`](docs/attachments.md) — attachment storage strategy.
- [`docs/replay.md`](docs/replay.md) — replay / requeue strategy.
- [`docs/local-development.md`](docs/local-development.md) — running the stack
  locally with Azurite + Service Bus emulator.
- [`docs/azure-deployment.md`](docs/azure-deployment.md) — production
  deployment, RBAC, and Graph application permissions.

## Non-goals

This service does **not**: classify, embed, summarize, route, or otherwise
interpret email content. It does not create tickets in YouTrack/Jira, run
LLMs, or coordinate downstream agents. Those live in independent consumers.
