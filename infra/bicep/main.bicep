// =====================================================================
// outlook-ingest — root Bicep template.
// Provisions: Storage account (blob + table), Service Bus namespace + queue +
// dead-letter-aware queue policy, Application Insights, App Service Plan
// (Linux/Python 3.12), Function App with system-assigned managed identity,
// and the RBAC role assignments the Function App needs.
// =====================================================================

@description('Short name used to derive resource names. Must be 3-13 lowercase chars.')
@minLength(3)
@maxLength(13)
param namePrefix string

@description('Azure region. Defaults to the resource group region.')
param location string = resourceGroup().location

@description('UPN or object id of the mailbox to ingest from.')
param mailboxUserId string

@description('Tenant id holding the mailbox app registration.')
param graphTenantId string

@description('Client (application) id of the Graph app registration.')
param graphClientId string

@description('Polling cadence (NCRONTAB).')
param pollSchedule string = '0 */5 * * * *'

@description('Tags applied to every resource.')
param tags object = {
  application: 'outlook-ingest'
  managed_by: 'bicep'
  layer: 'ingestion'
}

var unique = toLower(uniqueString(resourceGroup().id, namePrefix))
var storageName = toLower(replace('${namePrefix}stg${unique}', '-', ''))
var serviceBusName = '${namePrefix}-bus-${unique}'
var queueName = 'outlook.email.ingested'
var deadLetterQueueName = 'outlook.email.ingested.dlq'
var planName = '${namePrefix}-plan-${unique}'
var functionName = '${namePrefix}-func-${unique}'
var appInsightsName = '${namePrefix}-ai-${unique}'

var rawContainerName = 'raw-emails'
var attachmentsContainerName = 'attachments'
var idempotencyTableName = 'ingestidempotency'

// ----- Storage --------------------------------------------------------

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  tags: tags
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: true
    supportsHttpsTrafficOnly: true
    publicNetworkAccess: 'Enabled'
    encryption: {
      services: {
        blob: { enabled: true }
        table: { enabled: true }
      }
      keySource: 'Microsoft.Storage'
    }
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    deleteRetentionPolicy: { enabled: true, days: 30 }
    containerDeleteRetentionPolicy: { enabled: true, days: 30 }
  }
}

resource rawContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: rawContainerName
  properties: { publicAccess: 'None' }
}

resource attachmentsContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: attachmentsContainerName
  properties: { publicAccess: 'None' }
}

resource tableService 'Microsoft.Storage/storageAccounts/tableServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource idempotencyTable 'Microsoft.Storage/storageAccounts/tableServices/tables@2023-05-01' = {
  parent: tableService
  name: idempotencyTableName
}

// ----- Service Bus ----------------------------------------------------

resource serviceBus 'Microsoft.ServiceBus/namespaces@2024-01-01' = {
  name: serviceBusName
  location: location
  tags: tags
  sku: { name: 'Standard', tier: 'Standard' }
  properties: { minimumTlsVersion: '1.2' }
}

resource queue 'Microsoft.ServiceBus/namespaces/queues@2024-01-01' = {
  parent: serviceBus
  name: queueName
  properties: {
    defaultMessageTimeToLive: 'P14D'
    deadLetteringOnMessageExpiration: true
    maxDeliveryCount: 10
    lockDuration: 'PT5M'
    enablePartitioning: false
    requiresDuplicateDetection: true
    duplicateDetectionHistoryTimeWindow: 'PT10M'
    forwardDeadLetteredMessagesTo: deadLetterQueueName
  }
  dependsOn: [
    deadLetterQueue
  ]
}

resource deadLetterQueue 'Microsoft.ServiceBus/namespaces/queues@2024-01-01' = {
  parent: serviceBus
  name: deadLetterQueueName
  properties: {
    defaultMessageTimeToLive: 'P30D'
    maxDeliveryCount: 10
    lockDuration: 'PT5M'
  }
}

// ----- Observability --------------------------------------------------

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    IngestionMode: 'LogAnalytics'
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

// ----- Function App ---------------------------------------------------

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: planName
  location: location
  tags: tags
  sku: { name: 'Y1', tier: 'Dynamic' }
  properties: { reserved: true } // Linux
}

resource functionApp 'Microsoft.Web/sites@2023-12-01' = {
  name: functionName
  location: location
  tags: tags
  kind: 'functionapp,linux'
  identity: { type: 'SystemAssigned' }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      appSettings: [
        { name: 'AzureWebJobsStorage__accountName', value: storage.name }
        { name: 'AzureWebJobsStorage__credential', value: 'managedidentity' }
        { name: 'FUNCTIONS_WORKER_RUNTIME', value: 'python' }
        { name: 'FUNCTIONS_EXTENSION_VERSION', value: '~4' }
        { name: 'PYTHON_ENABLE_WORKER_EXTENSIONS', value: '1' }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
        { name: 'GRAPH_TENANT_ID', value: graphTenantId }
        { name: 'GRAPH_CLIENT_ID', value: graphClientId }
        { name: 'GRAPH_MAILBOX_USER_ID', value: mailboxUserId }
        { name: 'GRAPH_MAILBOX_FOLDER', value: 'Inbox' }
        { name: 'GRAPH_PAGE_SIZE', value: '25' }
        { name: 'AZURE_STORAGE_ACCOUNT', value: storage.name }
        { name: 'AZURE_STORAGE_CONTAINER_RAW', value: rawContainerName }
        { name: 'AZURE_STORAGE_CONTAINER_ATTACHMENTS', value: attachmentsContainerName }
        { name: 'SERVICEBUS_NAMESPACE', value: serviceBus.name }
        { name: 'SERVICEBUS_QUEUE', value: queueName }
        { name: 'IDEMPOTENCY_TABLE_NAME', value: idempotencyTableName }
        { name: 'LOG_LEVEL', value: 'INFO' }
        { name: 'POLL_SCHEDULE', value: pollSchedule }
        { name: 'EVENT_TYPE', value: 'outlook.email.ingested' }
        { name: 'EVENT_VERSION', value: '1' }
      ]
    }
  }
}

// ----- RBAC -----------------------------------------------------------
// Built-in role definition ids — see https://learn.microsoft.com/azure/role-based-access-control/built-in-roles
var roleStorageBlobDataContributor = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
)
var roleStorageTableDataContributor = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3'
)
var roleServiceBusDataSender = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  '69a216fc-b8fb-44d8-bc22-1f3c2cd27a39'
)

resource blobRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, functionApp.id, 'blob-data-contributor')
  scope: storage
  properties: {
    principalId: functionApp.identity.principalId
    roleDefinitionId: roleStorageBlobDataContributor
    principalType: 'ServicePrincipal'
  }
}

resource tableRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, functionApp.id, 'table-data-contributor')
  scope: storage
  properties: {
    principalId: functionApp.identity.principalId
    roleDefinitionId: roleStorageTableDataContributor
    principalType: 'ServicePrincipal'
  }
}

resource serviceBusRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(serviceBus.id, functionApp.id, 'sb-sender')
  scope: serviceBus
  properties: {
    principalId: functionApp.identity.principalId
    roleDefinitionId: roleServiceBusDataSender
    principalType: 'ServicePrincipal'
  }
}

// ----- Outputs --------------------------------------------------------

output functionAppName string = functionApp.name
output functionAppPrincipalId string = functionApp.identity.principalId
output storageAccountName string = storage.name
output serviceBusNamespace string = serviceBus.name
output queueName string = queueName
output deadLetterQueueName string = deadLetterQueueName
output appInsightsName string = appInsights.name
