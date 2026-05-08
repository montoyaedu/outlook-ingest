# Azure deployment

## Provision infrastructure

```bash
RG=outlook-ingest-rg
LOCATION=westeurope

az group create --name "$RG" --location "$LOCATION"

az deployment group create \
  --resource-group "$RG" \
  --template-file infra/bicep/main.bicep \
  --parameters infra/bicep/main.bicepparam
```

The deployment outputs include `functionAppName`, `functionAppPrincipalId`,
`storageAccountName`, `serviceBusNamespace`, and the queue / DLQ names.

## Grant Microsoft Graph application permissions

Application permissions for managed identities cannot be assigned via the
portal. Use Microsoft Graph itself:

```bash
PRINCIPAL_ID=$(az deployment group show \
  --resource-group "$RG" --name main \
  --query properties.outputs.functionAppPrincipalId.value -o tsv)

# Microsoft Graph service principal id is constant per tenant — fetch it.
GRAPH_SP_ID=$(az ad sp list --filter "appId eq '00000003-0000-0000-c000-000000000000'" --query "[0].id" -o tsv)

# App role id for `Mail.Read` (constant). See https://learn.microsoft.com/graph/permissions-reference
MAIL_READ_ROLE_ID=810c84a8-4a9e-49e6-bf7d-12d183f40d01

az rest --method POST \
  --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$PRINCIPAL_ID/appRoleAssignments" \
  --body "{
    \"principalId\": \"$PRINCIPAL_ID\",
    \"resourceId\": \"$GRAPH_SP_ID\",
    \"appRoleId\": \"$MAIL_READ_ROLE_ID\"
  }"
```

Repeat with `Mail.ReadBasic` if you do not need bodies, or with
`MailboxSettings.Read` if you intend to manage subscriptions in the future.

## Publish the function app

From the repo root:

```bash
FUNC_NAME=$(az deployment group show \
  --resource-group "$RG" --name main \
  --query properties.outputs.functionAppName.value -o tsv)

cd functions
func azure functionapp publish "$FUNC_NAME" --python
```

`func` reads `host.json` and `requirements.txt`, builds the worker, and
uploads it. The Bicep deployment already configured the app settings, so the
function starts polling on its `POLL_SCHEDULE`.

## Verifying

```bash
# Check the timer trigger is firing
az functionapp log tail --resource-group "$RG" --name "$FUNC_NAME"

# Check Service Bus is receiving events
az servicebus queue show \
  --resource-group "$RG" \
  --namespace-name "$(az deployment group show ... -o tsv)" \
  --name outlook.email.ingested
```

A healthy poll logs `poll.start` followed by `poll.complete` with the number
of messages fetched/ingested.

## Rotating credentials

The system has no long-lived secrets in Azure when deployed with managed
identity. To rotate Graph permissions, repeat the `az rest` call with new
role ids and remove the old `appRoleAssignment`. To rotate Storage / Service
Bus access, role assignments are managed entirely by Bicep — re-deploy.

## Tearing down

```bash
az group delete --name "$RG" --yes --no-wait
```

Soft-deleted blobs survive for 30 days inside the deleted account; if you
need them gone immediately, purge the storage account first.
