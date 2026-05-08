# Replay strategy

Blob Storage is the source of truth. Queue messages are transient dispatch
events. That asymmetry is what makes replay possible.

## When you need replay

- A consumer was offline / crashing during a window of events and missed them.
- A new consumer comes online and needs to see a backfill.
- An event was published with a bug that broke a consumer; you fix the
  consumer and need to re-emit the events.
- Dead-letter messages need to be reprocessed after a fix.

## Producing replay events from blob

A replay tool (planned: `scripts/replay.py`) walks `raw-emails/{yyyy}/{mm}/{dd}`,
re-builds an `EmailIngestedEvent` from each `.eml` plus its sibling
attachments folder, and re-publishes it. Because the schema is fully
self-describing and consumers tolerate replays (de-dupe by `event_id` or
`message_id`), this is safe to run repeatedly.

## Re-publishing without re-fetching from Graph

Re-publishing is purely a **blob → Service Bus** operation. The replay tool
does NOT call Microsoft Graph; that means:

- No incremental Graph throttling impact.
- No risk of marking messages as read again (acknowledgement is a separate
  step, owned by the polling pipeline).
- No need for the original Graph credentials on the replay box.

## Idempotency on the consumer side

Consumers must treat any of the following as duplicates:

- Same `event_id` seen twice (Service Bus duplicate detection covers a
  10-minute window — replay almost certainly outlives that).
- Same `message_id` seen twice with a different `event_id` — the case for
  intentional replay; consumers should de-dupe on `message_id` for storage
  side-effects, then update derived state from the latest event.

## DLQ replay

Dead-lettered messages live on `outlook.email.ingested.dlq` for 30 days. Use
`az servicebus queue message peek` / `receive` to inspect, then republish to
the live queue once the underlying issue is fixed. This is a **first-class
operational workflow**; do not delete DLQ messages without a postmortem.

## Replay safety checklist

1. Identify the time window or `message_id` set you need to replay.
2. Snapshot consumer state if the consumer is not naturally idempotent.
3. Notify other consumers (replay events go to all subscribers).
4. Run the replay tool with `--dry-run` first; it logs the events it would emit.
5. Run for real with a sane `--max-rate` to avoid swamping consumers.
6. Verify with consumer-side metrics that the gap was closed.
