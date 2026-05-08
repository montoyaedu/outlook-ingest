# Architecture

## Goals (in order)

1. **Replayability** — never lose a message, never make the consumer the source of truth.
2. **Decoupling** — producers know nothing about consumers and vice-versa.
3. **Idempotency** — safe to retry every step, including the function-host re-invoking us after a transient failure.
4. **Operability** — JSON logs, correlation ids, dead-letter queue, env-driven config, container-friendly.

## Hexagonal layout

```
domain/        ← Pure types: MailMessage, Attachment, EmailIngestedEvent + ports
application/   ← IngestMailbox use case (orchestration only, no I/O)
adapters/      ← One subpackage per external system (Graph, Blob, ServiceBus, Idempotency)
functions/     ← Azure Functions glue — the only thing that talks to azure-functions
```

The use case knows nothing about Microsoft Graph or Service Bus — it talks only
to ports defined in `domain/ports.py`. Tests in `tests/application/` swap the
ports for in-memory fakes; production code uses the adapters under
`adapters/`. The composition root lives in `src/outlook_ingest/composition.py`
and is the **only** place where concrete adapters get assembled.

## Source of truth

**Blob Storage holds the canonical artifacts.** Queue messages are dispatch
events — small, immutable, replayable. If a consumer needs the email body it
downloads it from `blob_uri`; if it needs attachments, it follows the
`attachment_uris`. We never inline binary content into a queue message because:

- Service Bus has a 256 KB / 1 MB max message size depending on tier.
- Replay tooling can re-emit events from blob without ever touching Graph again.
- A purge of the queue does not destroy the underlying email data.

## Polling vs webhook

The service runs a timer-triggered **poller** by default. The HTTP-triggered
`graph/notifications` endpoint accepts Microsoft Graph change-notifications;
when invoked it currently kicks off a poll, which keeps the ingestion code
path single (and therefore single-tested). A future iteration will turn the
notification body's `resource` field into a targeted fetch — the use case is
unchanged, only the `MailSource` adapter learns a new method.

## Concurrency model

The function host invokes the timer trigger on its own schedule and may invoke
multiple instances under load. The pipeline is safe under concurrency because:

- `IdempotencyStore` (Azure Table conditional insert) makes the
  "first writer wins" guarantee.
- Blob writes use deterministic paths (`{yyyy}/{mm}/{dd}/{message_id}.eml`)
  with `overwrite=True`.
- Service Bus duplicate-detection is enabled with a 10-minute window matching
  the typical per-message processing budget.

## Per-message ordering

```
[1] is_processed?      ── yes → ack upstream, count duplicate, continue
        ↓ no
[2] put raw .eml
[3] put attachments
[4] mark_processed     ← idempotency commit
[5] publish event
[6] ack upstream (mark-as-read)
```

If the worker crashes between (4) and (5), the next poll re-fetches the
message but `is_processed=true` short-circuits the duplicate publish. Crashing
between (5) and (6) is benign — Service Bus duplicate detection covers us.

## Failure handling

- HTTP failures against Graph retry with exponential backoff (5 attempts).
- Service Bus publish retries 5x with backoff; if it still fails the message
  surfaces as a `failed_message_ids` entry, which is logged at `ERROR` and
  picked up next poll.
- The Service Bus queue is configured with `maxDeliveryCount=10` and
  `forwardDeadLetteredMessagesTo=outlook.email.ingested.dlq`, so consumers
  that fail repeatedly route into the DLQ for human inspection.

## Configuration

All settings come from environment variables (Azure App Settings in
production, `.env` / `local.settings.json` in dev). The split into
`GraphSettings`, `StorageSettings`, `ServiceBusSettings`, `IdempotencySettings`,
`AppSettings` mirrors the adapters that consume them.

## Observability

- `structlog` writes single-line JSON to stdout; the Functions runtime
  ingests stdout into Application Insights automatically.
- Every record carries `correlation_id` (a UUID minted per message) and a
  fixed `service` field. Adapters log domain-relevant fields like
  `message_id`, `event_id`, `blob_path`, `size_bytes`.
- Application Insights ingestion is enabled by Bicep; sampling excludes
  `Request` because timer triggers + per-poll fan-out are noisy.
