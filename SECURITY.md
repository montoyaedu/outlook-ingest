# Security & multi-tenant policy

`outlook-ingest` is designed to be **deployed in many Microsoft 365 tenants**.
Treat the repository like an open-source library: nothing tenant-specific
belongs in version control.

## What MUST NOT be committed

- Real Entra ID tenant IDs, application/client IDs, or client secrets.
- Real mailbox UPNs or Graph object IDs.
- Real Azure Storage / Service Bus connection strings or SAS tokens.
- Customer or organization names embedded in code, comments, or docs.
- `local.settings.json`, `.env`, `*.bicepparam` populated with real values.

## What is fine to commit

Microsoft public constants (the same in every tenant). For example:

| Value | Meaning |
|---|---|
| `00000003-0000-0000-c000-000000000000` | Microsoft Graph application id |
| `810c84a8-4a9e-49e6-bf7d-12d183f40d01` | Graph `Mail.Read` app role id |
| `ba92f5b4-2d11-453d-a403-e96b0029c9fe` | Storage Blob Data Contributor role |
| `0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3` | Storage Table Data Contributor role |
| `69a216fc-b8fb-44d8-bc22-1f3c2cd27a39` | Service Bus Data Sender role |

Generic placeholders are also fine — and required:

- `00000000-0000-0000-0000-000000000000` for tenant/client IDs.
- `user@example.onmicrosoft.com` for mailbox UPNs.
- `your-org` for any org-name slot in docs/URLs.

## Where real values live

| Environment | Where |
|---|---|
| Local development | `.env` and `functions/local.settings.json` (both gitignored). |
| Production | Azure Function App settings, populated by Bicep deployment params at deploy time. Secrets backed by Key Vault references when applicable. |
| CI | GitHub Actions encrypted secrets. Never inline. |

## Authentication model

The deployed Function App authenticates with a **system-assigned managed
identity**; no client secret ever lives on the server. Local development uses
either `az login` (delegated to the developer's Entra account) or, when a
client secret is required, the secret is read from a `.env` file that is
ignored by Git.

## Reporting a vulnerability

Open a [private security advisory](https://github.com/montoyaedu/outlook-ingest/security/advisories/new)
on GitHub. Do not file a public issue.

## Pre-commit checks

Before committing, scan your diff for:

1. Any GUID that is NOT in the public-constants table above.
2. Any email address that is not `*@example.com` / `*@example.onmicrosoft.com`.
3. Any string matching `Endpoint=sb://`, `DefaultEndpointsProtocol=`, or
   `AccountKey=`.

The repo's pre-commit hooks include `detect-private-key`; consider also
running [`gitleaks`](https://github.com/gitleaks/gitleaks) periodically.
