## Project constraints (LOAD-BEARING — read before any change)

`outlook-ingest` is a **multi-tenant tool** intended to be deployed in many
Microsoft 365 tenants. Anything tenant-specific must stay out of version
control. Concretely:

- **Never commit** real Entra tenant/client IDs, client secrets, mailbox UPNs,
  Storage/Service Bus connection strings, SAS tokens, or customer-specific org
  names.
- **Always use placeholders** in committed files: `00000000-0000-0000-0000-000000000000`,
  `user@example.onmicrosoft.com`, `your-org`.
- **Microsoft public constants are fine** (Graph app id `00000003-...c000-...`,
  Azure built-in role definition GUIDs, Graph app-role GUIDs) — they are the
  same in every tenant.
- Real values live in `.env`, `functions/local.settings.json`, Azure Function
  App settings (production), or GitHub Actions encrypted secrets — all of
  which are gitignored or out-of-repo.

See `SECURITY.md` for the full policy. Before staging changes, scan the diff
for any GUID, email, or connection string that does not look generic.

---

## Original task brief

Below is the brief that bootstrapped this project. It is kept here for
historical context — the live design lives under `docs/`.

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


<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:ca08a54f -->
## Beads Issue Tracker

This project uses **bd (beads)** for issue tracking. Run `bd prime` to see full workflow context and commands.

### Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --claim  # Claim work
bd close <id>         # Complete work
```

### Rules

- Use `bd` for ALL task tracking — do NOT use TodoWrite, TaskCreate, or markdown TODO lists
- Run `bd prime` for detailed command reference and session close protocol
- Use `bd remember` for persistent knowledge — do NOT use MEMORY.md files

## Session Completion

**When ending a work session**, you MUST complete ALL steps below. Work is NOT complete until `git push` succeeds.

**MANDATORY WORKFLOW:**

1. **File issues for remaining work** - Create issues for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **PUSH TO REMOTE** - This is MANDATORY:
   ```bash
   git pull --rebase
   bd dolt push
   git push
   git status  # MUST show "up to date with origin"
   ```
5. **Clean up** - Clear stashes, prune remote branches
6. **Verify** - All changes committed AND pushed
7. **Hand off** - Provide context for next session

**CRITICAL RULES:**
- Work is NOT complete until `git push` succeeds
- NEVER stop before pushing - that leaves work stranded locally
- NEVER say "ready to push when you are" - YOU must push
- If push fails, resolve and retry until it succeeds
<!-- END BEADS INTEGRATION -->
