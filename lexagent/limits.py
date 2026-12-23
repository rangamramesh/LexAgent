"""Abuse and cost protection for the public demo.

Two layers:
- RateLimiter: a few questions per minute per client IP. In-memory, so it is per running
  instance; good enough to stop a single script hammering one warm Lambda.
- DailyCap: a hard ceiling on questions per UTC day across all instances. With a DynamoDB
  table it is shared and atomic; without one it falls back to an in-memory counter.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any


class RateLimiter:
    def __init__(self, per_minute: int, clock=time.monotonic):
        self.per_minute, self.clock = per_minute, clock
        self.hits: dict[str, deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str) -> bool:
        if self.per_minute <= 0:
            return True
        now = self.clock()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] >= 60:
                q.popleft()
            if len(q) >= self.per_minute:
                return False
            q.append(now)
            return True


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class DailyCap:
    """Counts questions per UTC day and refuses once `cap` is reached. cap <= 0 disables it."""

    def __init__(self, cap: int, table: str = "", client: Any | None = None, today=_today):
        self.cap, self.table, self.today = cap, table, today
        self.client = client
        self.counts: dict[str, int] = defaultdict(int)
        self.lock = threading.Lock()
        if cap > 0 and table and client is None:
            import boto3
            self.client = boto3.client("dynamodb")

    def take(self) -> bool:
        if self.cap <= 0:
            return True
        day = self.today()
        if not self.table:
            with self.lock:
                if self.counts[day] >= self.cap:
                    return False
                self.counts[day] += 1
                return True
        try:
            self.client.update_item(
                TableName=self.table,
                Key={"day": {"S": day}},
                UpdateExpression="ADD questions :one SET expires_at = :exp",
                ConditionExpression="attribute_not_exists(questions) OR questions < :cap",
                ExpressionAttributeValues={":one": {"N": "1"}, ":cap": {"N": str(self.cap)},
                                           ":exp": {"N": str(int(time.time()) + 3 * 86400)}},
            )
            return True
        except Exception as e:
            if type(e).__name__ == "ConditionalCheckFailedException" or "ConditionalCheckFailed" in str(e):
                return False
            raise
