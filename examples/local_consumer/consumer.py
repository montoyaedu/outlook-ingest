"""Example local consumer for the `outlook.email.ingested` queue.

Demonstrates the **independent consumer** philosophy:

* The producer (this repo's Function App) does not track who has consumed what.
* Each consumer keeps its OWN checkpoint — a JSON file in this example,
  but it could be anything (its own database, redis offsets, etc).
* The event payload only carries pointers; downloading the .eml/attachments
  is the consumer's responsibility.

Run::

    pip install azure-servicebus azure-storage-blob azure-identity
    python consumer.py
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
from pathlib import Path

from azure.identity.aio import DefaultAzureCredential
from azure.servicebus.aio import ServiceBusClient
from azure.storage.blob.aio import BlobClient

QUEUE_NAME = os.environ.get("SERVICEBUS_QUEUE", "outlook.email.ingested")
NAMESPACE = os.environ["SERVICEBUS_NAMESPACE"]
CHECKPOINT_FILE = Path(os.environ.get("CONSUMER_CHECKPOINT", "./consumer-checkpoint.json"))
DOWNLOAD_DIR = Path(os.environ.get("CONSUMER_DOWNLOAD_DIR", "./downloads"))


def _load_checkpoint() -> set[str]:
    if not CHECKPOINT_FILE.exists():
        return set()
    return set(json.loads(CHECKPOINT_FILE.read_text()))


def _save_checkpoint(seen: set[str]) -> None:
    CHECKPOINT_FILE.write_text(json.dumps(sorted(seen)))


async def _download_blob(uri: str, credential: DefaultAzureCredential, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    async with BlobClient.from_blob_url(uri, credential=credential) as client:
        stream = await client.download_blob()
        dest.write_bytes(await stream.readall())


async def main() -> None:
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    seen = _load_checkpoint()

    stop = asyncio.Event()

    def _handle_signal(*_: object) -> None:
        stop.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    credential = DefaultAzureCredential()
    fqns = f"{NAMESPACE}.servicebus.windows.net"

    async with ServiceBusClient(fully_qualified_namespace=fqns, credential=credential) as client:
        async with client.get_queue_receiver(QUEUE_NAME) as receiver:
            print(f"[consumer] listening on {QUEUE_NAME}@{fqns}")
            while not stop.is_set():
                msgs = await receiver.receive_messages(max_message_count=10, max_wait_time=5)
                for msg in msgs:
                    payload = json.loads(b"".join(msg.body).decode("utf-8"))
                    event_id = payload["event_id"]
                    if event_id in seen:
                        await receiver.complete_message(msg)
                        continue

                    print(f"[consumer] event {event_id} subject={payload['subject']!r}")

                    raw_dest = DOWNLOAD_DIR / f"{payload['message_id']}.eml"
                    await _download_blob(payload["blob_uri"], credential, raw_dest)

                    for ref in payload.get("attachment_uris", []):
                        att_dest = DOWNLOAD_DIR / "attachments" / payload["message_id"] / ref["name"]
                        await _download_blob(ref["blob_uri"], credential, att_dest)

                    seen.add(event_id)
                    _save_checkpoint(seen)
                    await receiver.complete_message(msg)

    await credential.close()
    print("[consumer] stopped cleanly")


if __name__ == "__main__":
    asyncio.run(main())
