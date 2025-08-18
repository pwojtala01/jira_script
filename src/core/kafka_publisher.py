"""src.core.kafka_publisher.py."""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from collections.abc import Sequence

from aiokafka import AIOKafkaProducer

KAFKA_BROKERS = os.getenv("KAFKA_BROKERS", "redpanda:9092")
KAFKA_TOPIC_SYNC = os.getenv("KAFKA_TOPIC_SYNC", "jira.sync.request")


def _payload(
    issue_keys: Sequence[str],
    event_type: str,
    requested_by: str | None,
    correlation_id: str | None,
) -> tuple[bytes, str]:
    """Buduje payload JSON i zwraca (bytes, correlation_id)."""
    keys = [k for k in issue_keys if k]
    keys = list(dict.fromkeys(keys))  # dedupe
    if not keys:
        raise ValueError("issue_keys cannot be empty")

    corr = correlation_id or str(uuid.uuid4())
    payload = {
        "type": event_type,
        "issue_keys": keys,
        "requested_by": requested_by,
        "correlation_id": corr,
    }
    return json.dumps(payload, separators=(",", ":")).encode("utf-8"), corr


async def _send_once(value: bytes, key: bytes, topic: str | None = None) -> None:
    """Tworzy producenta, wysyła 1 wiadomość i zamyka połączenie."""
    brokers = [b.strip() for b in KAFKA_BROKERS.split(",") if b.strip()]
    producer = AIOKafkaProducer(bootstrap_servers=brokers, linger_ms=10)
    await producer.start()
    try:
        await producer.send_and_wait(topic or KAFKA_TOPIC_SYNC, key=key, value=value)
    finally:
        await producer.stop()


async def publish_sync_request_async(
    issue_keys: Sequence[str],
    event_type: str,
    requested_by: str | None = None,
    correlation_id: str | None = None,
    topic: str | None = None,
) -> None:
    """Asynchroniczna wersja — użyj w async kontekście."""
    value, corr = _payload(issue_keys, event_type, requested_by, correlation_id)
    await _send_once(value, corr.encode("utf-8"), topic)


def publish_sync_request(
    issue_keys: Sequence[str],
    event_type: str,
    requested_by: str | None = None,
    correlation_id: str | None = None,
    topic: str | None = None,
) -> None:
    """Synchronijna wersja — wywołuj z endpointów sync."""
    value, corr = _payload(issue_keys, event_type, requested_by, correlation_id)
    # Tworzymy nową pętlę na czas wysyłki, więc nie ma konfliktu z innymi loopami.
    asyncio.run(_send_once(value, corr.encode("utf-8"), topic))
