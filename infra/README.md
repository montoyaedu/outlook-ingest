# Infrastructure

Bicep templates that provision the Azure footprint for `outlook-ingest`.

## Resources created

| Resource | Purpose |
|---|---|
| Storage Account (StorageV2) | Hosts blob containers `raw-emails` + `attachments`, table `ingestidempotency`, and the Function App's runtime storage. |
| Service Bus Namespace (Standard) | `outlook.email.ingested` queue with duplicate detection + auto-DLQ forwarding to `outlook.email.ingested.dlq`. |
| App Service Plan (Linux Y1) | Consumption plan for the Function App. |
| Function App (Python 3.12) | Runs the polling timer + webhook HTTP endpoint. System-assigned managed identity. |
| Application Insights | Telemetry for the Function App. |
| Role assignments | Blob Data Contributor, Table Data Contributor, Service Bus Data Sender — all scoped to the function app's identity. |

## Deploy

```bash
RG=outlook-ingest-rg
LOCATION=westeurope

az group create --name "$RG" --location "$LOCATION"

az deployment group create \
  --resource-group "$RG" \
  --template-file infra/bicep/main.bicep \
  --parameters infra/bicep/main.bicepparam
```

After the deployment, publish the function app:

```bash
cd functions
func azure functionapp publish "$(az deployment group show \
  --resource-group "$RG" --name main \
  --query properties.outputs.functionAppName.value -o tsv)"
```

## Granting Graph access

The Function App's managed identity needs Microsoft Graph `Mail.Read` (or
`Mail.ReadBasic`) **application** permission. App permissions cannot be
assigned through the portal for managed identities — use the script under
`scripts/grant-graph-permissions.ps1` (TODO) or run the equivalent
`az rest` calls documented in `docs/azure-deployment.md`.
