from __future__ import annotations

import pytest

from outlook_ingest.adapters.idempotency import InMemoryIdempotencyStore


async def test_in_memory_marks_and_detects() -> None:
    store = InMemoryIdempotencyStore()
    assert await store.is_processed("m1") is False
    await store.mark_processed("m1", blob_uri="u")
    assert await store.is_processed("m1") is True


async def test_in_memory_separate_keys_independent() -> None:
    store = InMemoryIdempotencyStore()
    await store.mark_processed("m1", blob_uri="u1")
    assert await store.is_processed("m2") is False


@pytest.mark.parametrize("missing", [True, False])
async def test_in_memory_double_mark_is_safe(missing: bool) -> None:
    store = InMemoryIdempotencyStore()
    if not missing:
        await store.mark_processed("m1", blob_uri="u1")
    await store.mark_processed("m1", blob_uri="u2")
    assert await store.is_processed("m1") is True
