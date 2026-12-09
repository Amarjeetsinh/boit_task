"""Thread-safe and distributed idempotency handling with single-flight coalescing."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import threading
import time
from typing import Any, Literal

from app.config import Settings, get_settings
from app.schemas.analytics import ConversationMessage


class IdempotencyConflictError(Exception):
    """Raised when an Idempotency-Key is reused with a different request payload."""

    def __init__(self, message: str, idempotency_key: str) -> None:
        super().__init__(message)
        self.message = message
        self.idempotency_key = idempotency_key


class IdempotencyInFlightError(Exception):
    """Raised when a concurrent duplicate request times out waiting for the leader."""

    def __init__(self, message: str, idempotency_key: str) -> None:
        super().__init__(message)
        self.message = message
        self.idempotency_key = idempotency_key


@dataclass(frozen=True)
class CachedOutcome:
    """Stored outcome for a completed or deterministically rejected idempotent request."""

    status_code: int
    body: dict[str, Any]
    outcome_kind: Literal["success", "client_error"] = "success"


@dataclass
class _MemoryEntry:
    fingerprint: str
    state: Literal["in_progress", "done"]
    created_at: float
    expires_at: float
    done_event: threading.Event = field(default_factory=threading.Event)
    outcome: CachedOutcome | None = None


@dataclass(frozen=True)
class AcquireResult:
    """Result of acquiring an idempotency slot."""

    role: Literal["leader", "replayed", "coalesced"]
    cached: CachedOutcome | None = None


def compute_request_fingerprint(
    question: str,
    history: list[ConversationMessage] | None = None,
) -> str:
    """Compute canonical SHA-256 fingerprint for an analytics request."""
    normalized_q = " ".join(question.strip().split())
    serialized_hist = [
        {"role": m.role, "content": " ".join(m.content.strip().split())}
        for m in (history or [])
    ]
    payload = json.dumps(
        {"question": normalized_q, "conversation_history": serialized_hist},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class InMemoryIdempotencyStore:
    """Thread-safe in-memory idempotency store supporting single-flight coalescing."""

    def __init__(self, ttl_seconds: int = 300, max_entries: int = 2000) -> None:
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._entries: dict[str, _MemoryEntry] = {}

    def _evict_expired(self, now: float) -> None:
        expired_keys = [k for k, v in self._entries.items() if v.expires_at <= now and v.state == "done"]
        for k in expired_keys:
            self._entries.pop(k, None)

        if len(self._entries) > self._max_entries:
            done_sorted = sorted(
                ((k, v.created_at) for k, v in self._entries.items() if v.state == "done"),
                key=lambda item: item[1],
            )
            overflow = len(self._entries) - self._max_entries
            for k, _ in done_sorted[:overflow]:
                self._entries.pop(k, None)

    def acquire(
        self,
        key: str,
        fingerprint: str,
        wait_timeout_s: float = 10.0,
    ) -> AcquireResult:
        """Acquire leader lock for an Idempotency-Key or replay/coalesce existing request."""
        now = time.monotonic()
        entry_to_wait: _MemoryEntry | None = None

        with self._lock:
            self._evict_expired(now)
            existing = self._entries.get(key)
            if existing is not None:
                if existing.fingerprint != fingerprint:
                    raise IdempotencyConflictError(
                        "Idempotency-Key was already used with a different question or conversation history.",
                        idempotency_key=key,
                    )
                if existing.state == "done" and existing.outcome is not None:
                    return AcquireResult(role="replayed", cached=existing.outcome)
                entry_to_wait = existing
            else:
                self._entries[key] = _MemoryEntry(
                    fingerprint=fingerprint,
                    state="in_progress",
                    created_at=now,
                    expires_at=now + self._ttl,
                )
                return AcquireResult(role="leader")

        # Concurrent duplicate: wait on leader's completion event outside the global lock
        finished = entry_to_wait.done_event.wait(timeout=wait_timeout_s)
        if not finished:
            raise IdempotencyInFlightError(
                "A request with this Idempotency-Key is currently in progress. Retry shortly.",
                idempotency_key=key,
            )

        with self._lock:
            latest = self._entries.get(key)
            if latest is not None and latest.state == "done" and latest.outcome is not None:
                return AcquireResult(role="coalesced", cached=latest.outcome)
            # Leader failed transiently and released the key; allow caller to retry as new leader
            new_now = time.monotonic()
            self._entries[key] = _MemoryEntry(
                fingerprint=fingerprint,
                state="in_progress",
                created_at=new_now,
                expires_at=new_now + self._ttl,
            )
            return AcquireResult(role="leader")

    def complete(self, key: str, outcome: CachedOutcome) -> None:
        """Store completed outcome and wake any coalesced duplicate callers."""
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return
            entry.state = "done"
            entry.outcome = outcome
            entry.expires_at = time.monotonic() + self._ttl
            entry.done_event.set()

    def release(self, key: str) -> None:
        """Release an in-progress key after transient error so retries can succeed."""
        with self._lock:
            entry = self._entries.pop(key, None)
            if entry is not None:
                entry.done_event.set()


class RedisIdempotencyStore:
    """Distributed Redis-backed idempotency store across multiple API/Celery workers."""

    def __init__(self, redis_url: str, ttl_seconds: int = 300) -> None:
        import redis

        self._client = redis.Redis.from_url(redis_url, decode_responses=True)
        self._ttl = ttl_seconds

    def _redis_key(self, key: str) -> str:
        return f"analyst:idempotency:{key}"

    def acquire(
        self,
        key: str,
        fingerprint: str,
        wait_timeout_s: float = 10.0,
    ) -> AcquireResult:
        rkey = self._redis_key(key)
        initial_payload = json.dumps({"state": "in_progress", "fingerprint": fingerprint})

        if self._client.set(rkey, initial_payload, nx=True, ex=self._ttl):
            return AcquireResult(role="leader")

        deadline = time.monotonic() + wait_timeout_s
        while True:
            raw = self._client.get(rkey)
            if raw is None:
                # Key expired or was released on transient failure; try acquiring again
                if self._client.set(rkey, initial_payload, nx=True, ex=self._ttl):
                    return AcquireResult(role="leader")
                if time.monotonic() >= deadline:
                    raise IdempotencyInFlightError(
                        "Concurrent request with this Idempotency-Key did not finish in time.",
                        idempotency_key=key,
                    )
                time.sleep(0.05)
                continue

            record = json.loads(raw)
            if record.get("fingerprint") != fingerprint:
                raise IdempotencyConflictError(
                    "Idempotency-Key was already used with a different question or conversation history.",
                    idempotency_key=key,
                )

            if record.get("state") == "done":
                outcome_raw = record["outcome"]
                return AcquireResult(
                    role="replayed",
                    cached=CachedOutcome(
                        status_code=int(outcome_raw["status_code"]),
                        body=outcome_raw["body"],
                        outcome_kind=outcome_raw.get("outcome_kind", "success"),
                    ),
                )

            if time.monotonic() >= deadline:
                raise IdempotencyInFlightError(
                    "A request with this Idempotency-Key is currently in progress. Retry shortly.",
                    idempotency_key=key,
                )
            time.sleep(0.05)

    def complete(self, key: str, outcome: CachedOutcome) -> None:
        rkey = self._redis_key(key)
        raw = self._client.get(rkey)
        fingerprint = json.loads(raw).get("fingerprint", "") if raw else ""
        payload = json.dumps(
            {
                "state": "done",
                "fingerprint": fingerprint,
                "outcome": {
                    "status_code": outcome.status_code,
                    "body": outcome.body,
                    "outcome_kind": outcome.outcome_kind,
                },
            }
        )
        self._client.set(rkey, payload, ex=self._ttl)

    def release(self, key: str) -> None:
        self._client.delete(self._redis_key(key))


_store_singleton: InMemoryIdempotencyStore | RedisIdempotencyStore | None = None
_store_lock = threading.Lock()


def get_idempotency_store(
    settings: Settings | None = None,
) -> InMemoryIdempotencyStore | RedisIdempotencyStore:
    """Return configured idempotency store (Redis if reachable, else thread-safe in-memory)."""
    global _store_singleton
    if _store_singleton is not None:
        return _store_singleton

    with _store_lock:
        if _store_singleton is not None:
            return _store_singleton
        cfg = settings or get_settings()
        if cfg.redis_url:
            try:
                store = RedisIdempotencyStore(
                    cfg.redis_url,
                    ttl_seconds=cfg.idempotency_ttl_seconds,
                )
                store._client.ping()
                _store_singleton = store
                return _store_singleton
            except Exception:
                pass
        _store_singleton = InMemoryIdempotencyStore(ttl_seconds=cfg.idempotency_ttl_seconds)
        return _store_singleton
