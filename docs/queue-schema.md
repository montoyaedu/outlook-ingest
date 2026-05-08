# Queue schema — `outlook.email.ingested`

Each message body is a single UTF-8 JSON object conforming to the schema below.
Application properties duplicate a small subset of fields so subscribers can
filter at the broker without deserializing.

## Service Bus message envelope

| Service Bus field    | Value                                                |
|----------------------|------------------------------------------------------|
| `message_id`         | `event_id` (UUID v4)                                 |
| `correlation_id`     | `correlation.correlation_id`                         |
| `subject`            | `event_type` (always `outlook.email.ingested` today) |
| `content_type`       | `application/json`                                   |
| `application_properties.event_type`        | `outlook.email.ingested`        |
| `application_properties.event_version`     | `1`                             |
| `application_properties.internet_message_id` | RFC 5322 message id           |
| `application_properties.has_attachments`   | `bool`                          |

## Body — `EmailIngestedEvent` (v1)

```json
{
  "event_id": "11111111-1111-1111-1111-111111111111",
  "event_type": "outlook.email.ingested",
  "event_version": 1,
  "occurred_at": "2026-05-08T12:00:00Z",
  "message_id": "AAMkAG...001",
  "internet_message_id": "<abc@example.com>",
  "subject": "RE: project status",
  "sender": { "address": "alice@example.com", "name": "Alice" },
  "recipients": [
    { "address": "bob@example.com", "name": "Bob" }
  ],
  "cc_recipients": [],
  "received_at": "2026-05-08T11:59:00Z",
  "blob_uri": "https://acct.blob.core.windows.net/raw-emails/2026/05/08/AAMkAG...001.eml",
  "attachment_uris": [
    {
      "name": "report.pdf",
      "content_type": "application/pdf",
      "size_bytes": 12345,
      "blob_uri": "https://acct.blob.core.windows.net/attachments/AAMkAG...001/AAA-att-1/report.pdf"
    }
  ],
  "has_attachments": true,
  "correlation": {
    "correlation_id": "f6a8...",
    "causation_id": null,
    "source": "outlook-ingest",
    "producer_version": "0.1.0"
  }
}
```

## Versioning rules

- `event_version` is monotonically increasing.
- Removing or renaming a field, narrowing a type, or changing the meaning of
  a value is a **breaking change** → bump version.
- Adding optional fields is non-breaking.
- Consumers MUST tolerate unknown fields (forward-compatibility).
- Consumers MUST validate `event_version` against a list of versions they
  understand and route unknown versions to a quarantine queue.

## Field reference

| Field | Type | Required | Notes |
|---|---|---|---|
| `event_id` | UUID v4 | yes | Unique per event; duplicate detection key. |
| `event_type` | string | yes | `outlook.email.ingested`. |
| `event_version` | integer | yes | Starts at `1`. |
| `occurred_at` | RFC 3339 timestamp | yes | When the event was minted. |
| `message_id` | string | yes | Graph immutable id (stable across folder moves). |
| `internet_message_id` | string | yes | RFC 5322 `Message-Id`. |
| `subject` | string | yes | May be empty string. |
| `sender` | `EmailRecipient` | yes | |
| `recipients` | `EmailRecipient[]` | yes | TO recipients. |
| `cc_recipients` | `EmailRecipient[]` | no, default `[]` | |
| `received_at` | RFC 3339 timestamp | yes | From Graph `receivedDateTime`. |
| `blob_uri` | URL | yes | Canonical .eml URI. |
| `attachment_uris` | `AttachmentRef[]` | no, default `[]` | One entry per `fileAttachment`. |
| `has_attachments` | boolean | yes | Convenience for filtering. |
| `correlation` | `CorrelationMetadata` | yes | See below. |

### `EmailRecipient`

| Field | Type | Required |
|---|---|---|
| `address` | RFC 5322 email | yes |
| `name` | string | no |

### `AttachmentRef`

| Field | Type | Required |
|---|---|---|
| `name` | string | yes |
| `content_type` | string | yes |
| `size_bytes` | integer ≥ 0 | yes |
| `blob_uri` | URL | yes |

### `CorrelationMetadata`

| Field | Type | Required | Notes |
|---|---|---|---|
| `correlation_id` | string | yes | Trace across systems. |
| `causation_id` | string | no | The id that caused this event (e.g. webhook id). |
| `source` | string | yes | Defaults to `outlook-ingest`. |
| `producer_version` | string | yes | The publisher's package version. |
