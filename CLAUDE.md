execute `/metaswarm:setup`
initialite beads
ensure beads works
and start with the following plan

Create a GitHub project for an event-driven Outlook ingestion system deployed on Azure.

GOAL:
The system must ingest emails from a Microsoft 365 Outlook mailbox and publish lightweight immutable events to Azure Service Bus queues.

This is ONLY the ingestion layer.
Do NOT implement AI, semantic processing, ticketing logic, or triage yet.

ARCHITECTURE:

1. Source:
- Microsoft Graph API
- Support polling and webhook-ready architecture
- Read emails from a configurable mailbox/folder

2. Azure Ingestion Service:
- Implement as Azure Functions in Python
- Stateless
- Container-friendly
- Environment-variable driven configuration

3. Storage:
- Azure Blob Storage for:
  - raw .eml email files
  - attachments
- NEVER place binary attachments directly in queue messages

4. Queue:
- Azure Service Bus Queue
- Publish immutable lightweight events

5. Event Schema:
Each queue message must contain:
- event_id
- event_type
- event_version
- message_id
- internet_message_id
- subject
- sender
- recipients
- received_at
- blob_uri
- attachment_uris
- has_attachments
- correlation metadata

6. Replayability:
- Blob storage is the source of truth
- Queue messages are transient dispatch events
- Support future replay/requeue tooling
- Do not couple consumer state to producer

7. Consumer Philosophy:
Consumers are independent.
Each consumer manages its own checkpoints locally.

8. Security:
- Azure Managed Identity support
- Local development via Azure CLI auth
- Secrets via environment variables

9. Deliverables:
Generate:
- GitHub repository structure
- Azure Functions project
- Docker support
- Local development instructions
- Azure deployment instructions
- Terraform or Bicep infrastructure
- Example local consumer
- Queue schema documentation
- Attachment storage strategy
- Replay strategy documentation

10. Technologies:
- Python 3.12
- Azure Functions
- Azure Service Bus
- Azure Blob Storage
- Microsoft Graph API
- Pydantic
- Structured logging
- Async-first implementation

11. Non-goals:
Do NOT implement:
- AI
- embeddings
- semantic search
- ticket creation
- YouTrack integration
- LLMs
- orchestration agents

12. Additional requirements:
- Idempotent ingestion
- Correlation IDs
- Structured event envelopes
- Full observability/logging
- Dead-letter queue support
- Retry-safe processing
- Clean architecture
- Hexagonal architecture preferred

Generate production-grade code and documentation.
