# Attachment storage strategy

## Why off-load attachments

Service Bus has a hard message-size cap (256 KB on Standard, 1 MB on Premium).
Inlining attachments would:

- bound the system to small emails,
- inflate per-message cost on a tier sized for the worst case,
- make replay slow and bandwidth-expensive,
- and turn the queue into a binary-blob store, which is not what it is for.

Instead we put attachments where attachments belong: **Blob Storage**.

## Layout

```
container: attachments
└── {message_id}/
    └── {attachment_id}/
        └── {original_name}
```

- `message_id` is Graph's immutable id. Reusing it makes re-ingestion of the
  same email overwrite the same blobs (idempotent by construction).
- `attachment_id` is Graph's immutable id for the attachment, scoped to a
  message; it lets us round-trip to Graph if we ever need to re-fetch.
- `original_name` is preserved for human-readable downloads. Slashes/backslashes
  are replaced with `_`.

The raw `.eml` lives in a separate container (`raw-emails`) under a
date-partitioned path (`{yyyy}/{mm}/{dd}/{message_id}.eml`) so batch tooling
can scan a day's worth of mail without listing across the entire tenancy.

## Attachment types

Microsoft Graph distinguishes three attachment types:

| Type | Behaviour |
|---|---|
| `fileAttachment` | Off-loaded to blob — the only type supported in v1. |
| `itemAttachment` | Skipped (an embedded message); future work. |
| `referenceAttachment` | Skipped (cloud link); future work. |

Skipping is silent at the adapter layer but logged at `INFO`. The event still
ships with `has_attachments=true` if any file attachments existed; if a
message has only item/reference attachments today the event reports
`has_attachments=false`.

## Metadata

Every blob carries:

- `metadata.message_id`
- `metadata.attachment_id`
- `metadata.original_name`
- `Content-Type` set to the SMTP `Content-Type` value Graph reports.

Operators can list and inspect blobs with `az storage blob list` filtered by
metadata without ever decoding the body.

## Lifecycle

- Soft-delete is enabled for 30 days at both blob and container levels.
- Lifecycle rules (retention/tiering) are deliberately NOT set in v1 — we
  expect downstream (compliance/legal) policy to drive that decision per
  tenant.
- GDPR purges should run against blob storage as the source of truth, then
  emit a future `email.purged` event for downstream consumers.

## Security

- Container public access is `None`.
- Access from the Function App is through its **system-assigned managed
  identity** with the **Storage Blob Data Contributor** role scoped to the
  storage account.
- HTTPS-only and TLS 1.2 minimum are enforced at the storage account.
