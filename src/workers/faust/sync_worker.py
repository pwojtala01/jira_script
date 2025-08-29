"""src.workers.faust.sync_worker.py."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterable, Iterable

import faust
from src.core.sync import sync_issues_by_keys as _sync_impl

log = logging.getLogger(__name__)

BROKERS_RAW = os.getenv("KAFKA_BROKERS", "redpanda:9092")
# faust wymaga schematu "kafka://"
BROKER_URLS = ",".join([b if "://" in b else f"kafka://{b.strip()}" for b in BROKERS_RAW.split(",") if b.strip()])
TOPIC_SYNC = os.getenv("KAFKA_TOPIC_SYNC", "jira.sync.request")

SYNC_BATCH_SIZE = int(os.getenv("SYNC_BATCH_SIZE", "200"))

# ── APP/Topic ─────────────────────────────────────────────────────────────────
app = faust.App(
    "jira-sync-worker",
    broker=BROKER_URLS,
    value_serializer="raw",  # będziemy sami json.loads
    topic_partitions=6,
)

topic_sync = app.topic(TOPIC_SYNC)


async def perform_sync(issue_keys: list[str], correlation_id: str | None, event_type: str) -> None:
    """Calls real sync over keys in the thread (does not block the event loop)."""
    if not issue_keys:
        return

    loop = asyncio.get_running_loop()
    # _sync_impl jest funkcją synchroniczną → uruchamiamy w executorze
    saved = await loop.run_in_executor(None, _sync_impl, issue_keys)
    try:
        n = int(saved) if saved is not None else -1
    except Exception:
        n = -1
    log.info("Synced %d issues (corr=%s, type=%s)", n, correlation_id, event_type)


def _dedupe(seq: Iterable[str]) -> list[str]:
    return list(dict.fromkeys([s for s in seq if s]))


@app.agent(topic_sync)
async def sync_agent(stream: AsyncIterable[str | bytes]) -> None:
    """Sync agent."""
    async for raw in stream:
        try:
            data = json.loads(raw)
        except Exception:
            log.exception("Invalid payload (non-JSON) - skipping")
            continue

        issue_keys = _dedupe(data.get("issue_keys", []))
        if not issue_keys:
            continue

        event_type = data.get("type", "unknown")
        correlation_id = data.get("correlation_id")

        # Batchowanie w ramach jednego eventu (bez łączenia eventów - na start wystarczy)
        for i in range(0, len(issue_keys), SYNC_BATCH_SIZE):
            batch = issue_keys[i : i + SYNC_BATCH_SIZE]
            try:
                await perform_sync(batch, correlation_id, event_type)
            except Exception:
                # Nie wywracamy workera na jednym batchu
                log.exception("perform_sync error for batch=%d (corr=%s)", len(batch), correlation_id)


if __name__ == "__main__":
    app.main()
