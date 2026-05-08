# Example local consumer

A minimal Python consumer for the `outlook.email.ingested` queue. Demonstrates:

- Reading messages with `azure-servicebus`.
- Downloading the raw `.eml` and attachments from the URIs in the event.
- Maintaining a **local** checkpoint (JSON file) — the producer is unaware.

```bash
pip install azure-servicebus azure-storage-blob azure-identity
export SERVICEBUS_NAMESPACE=outlook-ingest-bus
az login
python consumer.py
```

Set `CONSUMER_CHECKPOINT` to choose where the JSON checkpoint is written and
`CONSUMER_DOWNLOAD_DIR` for the downloaded `.eml` / attachments.

## Why a JSON file?

To make a point: consumer state belongs to the consumer. Replace the JSON file
with Postgres, Redis, an EventHub offset table — whatever your downstream
system already uses. The producer is intentionally oblivious.
