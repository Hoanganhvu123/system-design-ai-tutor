"""Layer 2: Persistent LangGraph BaseStore (Cross-Thread Memory) & Node Cache providers.

Implements `SqliteLangGraphStore(BaseStore)` conforming to LangGraph 1.2's
official `BaseStore` contract (`batch` / `abatch` for `GetOp`, `PutOp`,
`SearchOp`, `ListNamespacesOp`), plus LangGraph `BaseCache` factory helpers
(`InMemoryCache` / `SqliteCache`) and per-user memory revision tracking for
automatic `CachePolicy` invalidation.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any

from langgraph.cache.memory import InMemoryCache
from langgraph.cache.sqlite import SqliteCache
from langgraph.store.base import (
    BaseStore,
    GetOp,
    Item,
    ListNamespacesOp,
    MatchCondition,
    Op,
    PutOp,
    Result,
    SearchItem,
    SearchOp,
)
from langgraph.store.memory import InMemoryStore

from deeptutor.runtime.home import get_runtime_home

_REVISION_LOCK = threading.Lock()
_MEMORY_REVISIONS: dict[str, int] = {}


def _sanitize_scope_key(user_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", (user_id or "default").strip())
    return cleaned[:64] or "default"


def bump_memory_revision(user_id: str) -> int:
    """Increment the monotonic revision counter for a user's long-term memory."""
    key = _sanitize_scope_key(user_id)
    with _REVISION_LOCK:
        nxt = _MEMORY_REVISIONS.get(key, 0) + 1
        _MEMORY_REVISIONS[key] = nxt
        return nxt


def get_memory_revision(user_id: str) -> int:
    """Return the current revision counter for a user's long-term memory."""
    if not (user_id or "").strip():
        return 0
    key = _sanitize_scope_key(user_id)
    with _REVISION_LOCK:
        return _MEMORY_REVISIONS.get(key, 0)


def _encode_namespace(namespace: tuple[str, ...]) -> str:
    return json.dumps([str(part) for part in namespace], ensure_ascii=False, separators=(",", ":"))


def _decode_namespace(raw: str) -> tuple[str, ...]:
    parsed = json.loads(raw)
    return tuple(str(part) for part in parsed)


def _parse_iso_dt(raw: str) -> datetime:
    try:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError:
        return datetime.now(UTC)


def _matches_prefix(namespace: tuple[str, ...], prefix: tuple[str, ...]) -> bool:
    if not prefix:
        return True
    if len(namespace) < len(prefix):
        return False
    return namespace[: len(prefix)] == prefix


def _matches_condition(namespace: tuple[str, ...], cond: MatchCondition) -> bool:
    path = tuple(str(p) for p in cond.path)
    if cond.match_type == "prefix":
        if len(namespace) < len(path):
            return False
        return all(p == "*" or n == p for n, p in zip(namespace[: len(path)], path, strict=True))
    if cond.match_type == "suffix":
        if len(namespace) < len(path):
            return False
        tail = namespace[len(namespace) - len(path) :]
        return all(p == "*" or n == p for n, p in zip(tail, path, strict=True))
    return True


def _apply_filter_operator(actual: Any, op_name: str, op_val: Any) -> bool:
    if op_name == "$eq":
        return bool(actual == op_val)
    if op_name == "$ne":
        return bool(actual != op_val)
    if op_name == "$in":
        return isinstance(op_val, (list, tuple, set)) and actual in op_val
    if op_name in {"$gt", "$gte", "$lt", "$lte"}:
        if actual is None or isinstance(actual, bool):
            return False
        try:
            a_num = float(actual)
            b_num = float(op_val)
        except (TypeError, ValueError):
            return False
        if op_name == "$gt":
            return a_num > b_num
        if op_name == "$gte":
            return a_num >= b_num
        if op_name == "$lt":
            return a_num < b_num
        return a_num <= b_num
    raise ValueError(f"Unsupported filter operator: {op_name}")


def _compare_filter_values(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict):
        if any(str(k).startswith("$") for k in expected):
            return all(
                _apply_filter_operator(actual, str(op_name), op_val)
                for op_name, op_val in expected.items()
            )
        if not isinstance(actual, dict):
            return False
        return all(_compare_filter_values(actual.get(k), v) for k, v in expected.items())
    if isinstance(expected, (list, tuple)):
        return (
            isinstance(actual, (list, tuple))
            and len(actual) == len(expected)
            and all(
                _compare_filter_values(a_item, e_item)
                for a_item, e_item in zip(actual, expected, strict=True)
            )
        )
    return bool(actual == expected)


def _matches_filter(value: dict[str, Any], flt: dict[str, Any] | None) -> bool:
    if not flt:
        return True
    return all(_compare_filter_values(value.get(k), expected) for k, expected in flt.items())


def _lexical_score(query: str, key: str, value: dict[str, Any]) -> float:
    all_tokens = re.findall(r"\w+", query.lower())
    if not all_tokens:
        return 0.0
    long_tokens = [tok for tok in all_tokens if len(tok) >= 2]
    tokens = long_tokens or all_tokens
    haystack = f"{key} {json.dumps(value, ensure_ascii=False)}".lower()
    hits = sum(1 for tok in tokens if tok in haystack)
    return round(hits / len(tokens), 4)


class SqliteLangGraphStore(BaseStore):
    """Durable WAL-mode SQLite implementation of LangGraph's `BaseStore`."""

    def __init__(self, conn: sqlite3.Connection, *, db_path: str = ":memory:") -> None:
        self._conn = conn
        self.db_path = db_path
        self._lock = threading.RLock()
        self._closed = False
        self.setup()

    def setup(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS langgraph_store_items (
                    namespace TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (namespace, key)
                )
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_lg_store_ns
                ON langgraph_store_items (namespace)
                """
            )
            self._conn.commit()

    def _exec_get(self, op: GetOp) -> Item | None:
        ns_json = _encode_namespace(op.namespace)
        row = self._conn.execute(
            """
            SELECT namespace, key, value, created_at, updated_at
            FROM langgraph_store_items
            WHERE namespace = ? AND key = ?
            """,
            (ns_json, str(op.key)),
        ).fetchone()
        if row is None:
            return None
        return Item(
            namespace=_decode_namespace(row[0]),
            key=str(row[1]),
            value=json.loads(row[2]),
            created_at=_parse_iso_dt(row[3]),
            updated_at=_parse_iso_dt(row[4]),
        )

    def _exec_put(self, op: PutOp) -> None:
        ns_json = _encode_namespace(op.namespace)
        key_str = str(op.key)
        if op.value is None:
            self._conn.execute(
                "DELETE FROM langgraph_store_items WHERE namespace = ? AND key = ?",
                (ns_json, key_str),
            )
            self._conn.commit()
        else:
            now_iso = datetime.now(UTC).isoformat()
            val_json = json.dumps(dict(op.value), ensure_ascii=False)
            self._conn.execute(
                """
                INSERT INTO langgraph_store_items (namespace, key, value, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(namespace, key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (ns_json, key_str, val_json, now_iso, now_iso),
            )
            self._conn.commit()
        if op.namespace:
            bump_memory_revision(op.namespace[0])

    def _exec_search(self, op: SearchOp) -> list[SearchItem]:
        rows = self._conn.execute(
            """
            SELECT namespace, key, value, created_at, updated_at
            FROM langgraph_store_items
            ORDER BY updated_at DESC, rowid DESC
            """
        ).fetchall()
        prefix = tuple(str(p) for p in op.namespace_prefix)
        matched: list[SearchItem] = []
        for ns_raw, key_raw, val_raw, created_raw, updated_raw in rows:
            ns = _decode_namespace(ns_raw)
            if not _matches_prefix(ns, prefix):
                continue
            val = json.loads(val_raw)
            if not _matches_filter(val, op.filter):
                continue
            score: float | None = None
            if op.query:
                score = _lexical_score(op.query, str(key_raw), val)
            matched.append(
                SearchItem(
                    namespace=ns,
                    key=str(key_raw),
                    value=val,
                    created_at=_parse_iso_dt(created_raw),
                    updated_at=_parse_iso_dt(updated_raw),
                    score=score,
                )
            )
        if op.query:
            matched.sort(key=lambda item: (item.score or 0.0, item.updated_at), reverse=True)
        offset = max(0, int(op.offset or 0))
        limit = max(0, int(op.limit if op.limit is not None else 10))
        return matched[offset : offset + limit]

    def _exec_list_namespaces(self, op: ListNamespacesOp) -> list[tuple[str, ...]]:
        rows = self._conn.execute(
            "SELECT DISTINCT namespace FROM langgraph_store_items"
        ).fetchall()
        found: set[tuple[str, ...]] = set()
        conditions = op.match_conditions or ()
        for (ns_raw,) in rows:
            ns = _decode_namespace(ns_raw)
            if conditions and not all(_matches_condition(ns, cond) for cond in conditions):
                continue
            if op.max_depth is not None and op.max_depth > 0:
                ns = ns[: op.max_depth]
            found.add(ns)
        ordered = sorted(found)
        offset = max(0, int(op.offset or 0))
        limit = max(0, int(op.limit if op.limit is not None else 100))
        return ordered[offset : offset + limit]

    def batch(self, ops: Iterable[Op]) -> list[Result]:
        op_list = list(ops)
        results: list[Result] = []
        with self._lock:
            for op in op_list:
                if isinstance(op, GetOp):
                    results.append(self._exec_get(op))
                elif isinstance(op, PutOp):
                    self._exec_put(op)
                    results.append(None)
                elif isinstance(op, SearchOp):
                    results.append(self._exec_search(op))
                elif isinstance(op, ListNamespacesOp):
                    results.append(self._exec_list_namespaces(op))
                else:
                    raise TypeError(f"Unsupported BaseStore operation: {type(op).__name__}")
        return results

    async def abatch(self, ops: Iterable[Op]) -> list[Result]:
        return await asyncio.to_thread(self.batch, list(ops))

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._closed = True
                self._conn.close()


def resolve_store_db_path(db_path: str | Path | None = None) -> Path | None:
    """Resolve persistent SQLite BaseStore path, or None for in-memory mode."""
    if db_path is not None:
        raw = str(db_path).strip()
        if raw.lower() in {"memory", ":memory:"}:
            return None
        return Path(db_path)

    env_override = os.getenv("DEEPTUTOR_LANGGRAPH_STORE_DB", "").strip()
    if env_override:
        if env_override.lower() in {"memory", ":memory:"}:
            return None
        return Path(env_override)

    return get_runtime_home() / "data" / "user" / ".runtime" / "langgraph_store.sqlite3"


class RevisionTrackingMemoryStore(InMemoryStore):
    """InMemoryStore that bumps per-user memory revision on writes for CachePolicy invalidation."""

    def batch(self, ops: Iterable[Op]) -> list[Result]:
        op_list = list(ops)
        results = super().batch(op_list)
        for op in op_list:
            if isinstance(op, PutOp) and op.namespace:
                bump_memory_revision(op.namespace[0])
        return results

    async def abatch(self, ops: Iterable[Op]) -> list[Result]:
        op_list = list(ops)
        results = await super().abatch(op_list)
        for op in op_list:
            if isinstance(op, PutOp) and op.namespace:
                bump_memory_revision(op.namespace[0])
        return results


class CloseableSqliteCache(SqliteCache):
    """SqliteCache exposing `.path` metadata and idempotent `.close()` for Windows-safe teardown."""

    def __init__(self, *, path: str, serde: Any | None = None) -> None:
        super().__init__(path=path, serde=serde)
        self.path = str(path)
        self._closed = False

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._closed = True
                self._conn.close()


def create_memory_store() -> RevisionTrackingMemoryStore:
    """Create a fresh LangGraph InMemoryStore with automatic CachePolicy revision invalidation."""
    return RevisionTrackingMemoryStore()


def create_sqlite_store(db_path: str | Path | None = None) -> SqliteLangGraphStore:
    """Create a WAL-mode SQLite LangGraph BaseStore safe for concurrent async graphs."""
    target = ":memory:" if db_path is None else str(db_path)
    if target != ":memory:":
        path = Path(target)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
    else:
        conn = sqlite3.connect(":memory:", check_same_thread=False)
    return SqliteLangGraphStore(conn, db_path=target)


def create_default_store(db_path: str | Path | None = None) -> BaseStore:
    """Create the default LangGraph cross-thread BaseStore (durable SQLite unless overridden)."""
    resolved = resolve_store_db_path(db_path)
    if resolved is None:
        return create_memory_store()
    return create_sqlite_store(resolved)


def describe_store(store: Any) -> dict[str, Any]:
    """Return structured metadata describing an active LangGraph BaseStore."""
    db_path = getattr(store, "db_path", None)
    is_sqlite = isinstance(store, SqliteLangGraphStore)
    return {
        "backend": type(store).__name__,
        "persistent": bool(is_sqlite and db_path and str(db_path) != ":memory:"),
        "db_path": str(db_path) if isinstance(db_path, (str, Path)) else None,
    }


def resolve_cache_db_path(cache_path: str | Path | None = None) -> Path | None:
    """Resolve optional SQLite node cache path, or None for in-memory cache mode."""
    if cache_path is not None:
        raw = str(cache_path).strip()
        if raw and raw.lower() not in {"memory", ":memory:"}:
            return Path(raw)
        return None

    env_override = os.getenv("DEEPTUTOR_LANGGRAPH_CACHE_DB", "").strip()
    if env_override and env_override.lower() not in {"memory", ":memory:"}:
        return Path(env_override)
    return None


def create_default_cache(cache_path: str | Path | None = None) -> Any:
    """Create the LangGraph node cache (`InMemoryCache` default, or `CloseableSqliteCache` when configured)."""
    resolved = resolve_cache_db_path(cache_path)
    if resolved is not None:
        resolved.parent.mkdir(parents=True, exist_ok=True)
        return CloseableSqliteCache(path=str(resolved))
    return InMemoryCache()


def describe_cache(cache: Any) -> dict[str, Any]:
    """Return structured metadata describing an active LangGraph node cache."""
    is_sqlite = isinstance(cache, SqliteCache)
    path = getattr(cache, "path", None)
    return {
        "backend": type(cache).__name__,
        "persistent": bool(is_sqlite and path and str(path) != ":memory:"),
        "db_path": str(path) if isinstance(path, (str, Path)) else None,
    }


def format_store_memories_for_prompt(
    user_id: str,
    *,
    preferences: list[Any],
    rubric_items: list[Any],
    max_chars: int = 900,
) -> str:
    """Format LangGraph BaseStore cross-thread items into a compact prompt summary."""
    if not preferences and not rubric_items:
        return ""
    lines = [f"# Learner Profile ({_sanitize_scope_key(user_id)})", ""]
    if preferences:
        lines.append("## Preferences")
        for item in sorted(preferences, key=lambda it: str(getattr(it, "key", ""))):
            val = getattr(item, "value", {}) or {}
            k = str(val.get("key") or getattr(item, "key", ""))
            v = str(val.get("value") or "")
            if k and v:
                lines.append(f"- {k}: {v}")
        lines.append("")
    if rubric_items:
        weak_counts: dict[str, int] = {}
        recent = rubric_items[:5]
        for item in rubric_items:
            val = getattr(item, "value", {}) or {}
            for w in val.get("weak_criteria") or []:
                weak_counts[str(w)] = weak_counts.get(str(w), 0) + 1
        if weak_counts:
            lines.append("## Recurring Growth Areas (Focus Next)")
            for name, count in sorted(weak_counts.items(), key=lambda pair: -pair[1])[:5]:
                lines.append(f"- {name} (flagged {count}x)")
            lines.append("")
        lines.append("## Recent Rubric Evaluations")
        for item in recent:
            val = getattr(item, "value", {}) or {}
            lines.append(
                f"- [{val.get('mode', 'tutor')}] {val.get('topic', '')}: "
                f"{val.get('score_100', 0)}/100 ({val.get('band', 'Senior')})"
            )
        lines.append("")
    text = "\n".join(lines).strip()
    if len(text) > max_chars:
        text = text[: max_chars - 1].rstrip() + "…"
    return text
