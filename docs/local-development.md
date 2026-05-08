# Local development

## Prerequisites

- Python 3.12 (`pyenv install 3.12.4` works fine)
- [Azure Functions Core Tools v4](https://learn.microsoft.com/azure/azure-functions/functions-run-local)
- [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli)
- [Azurite](https://github.com/Azure/Azurite) for local blob/queue/table emulation
- (Optional) [Service Bus emulator](https://learn.microsoft.com/azure/service-bus-messaging/service-bus-emulator-overview)

## Setup

```bash
git clone https://github.com/your-org/outlook-ingest && cd outlook-ingest
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev,functions]'

cp .env.example .env
cp functions/local.settings.json.example functions/local.settings.json

az login        # used by DefaultAzureCredential for Graph + (optionally) Azure
```

Fill in real values in `.env` for `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`,
`GRAPH_MAILBOX_USER_ID`, and either `GRAPH_CLIENT_SECRET` or rely on
`az login`.

## Running checks

```bash
ruff check .
ruff format --check .
mypy src
pytest --cov --cov-fail-under=100
```

The `pre-commit` hooks wire up the same set:

```bash
pre-commit install
```

## Running the Function App locally

In one shell, start Azurite (if you do not have a real Storage account):

```bash
azurite --silent --location ./.azurite
```

In another shell, start the Functions host:

```bash
cd functions
func start
```

The timer trigger fires per `POLL_SCHEDULE`. To force an immediate poll, hit
the webhook endpoint:

```bash
curl -X POST 'http://localhost:7071/api/graph/notifications' \
  -H 'Content-Type: application/json' \
  -d '{"value": []}'
```

## Running the example consumer

```bash
cd examples/local_consumer
SERVICEBUS_NAMESPACE=outlook-ingest-bus python consumer.py
```

It picks up messages from the live queue, downloads the `.eml` and
attachments to `./downloads/`, and writes a checkpoint to
`./consumer-checkpoint.json`. Stop with Ctrl-C; restart and it resumes from
where it left off.

## Permissions for Microsoft Graph (local dev)

For development, register an Entra ID app with **Application** permission
`Mail.Read` (no delegated user consent flow), grant admin consent, and use
the client id + tenant id from that app. With `az login` as a tenant admin
the same identity can be used end-to-end.

For production we use a system-assigned managed identity instead — see
`docs/azure-deployment.md`.
