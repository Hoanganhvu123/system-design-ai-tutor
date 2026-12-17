"""Layer 2: LangGraph checkpointer provider & lesson progress helpers."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping, Sequence
import os
from pathlib import Path
import sqlite3
from typing import Any

from langgraph.checkpoint.base import (
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
)
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver

from deeptutor.runtime.home import get_runtime_home


def resolve_checkpoint_db_path(db_path: str | Path | None = None) -> Path | None:
    """Resolve the persistent SQLite checkpointer path, or None for in-memory mode."""
    if db_path is not None:
        raw = str(db_path).strip()
        if raw.lower() in {"memory", ":memory:"}:
            return None
        return Path(db_path)

    env_override = os.getenv("DEEPTUTOR_LANGGRAPH_CHECKPOINT_DB", "").strip()
    if env_override:
        if env_override.lower() in {"memory", ":memory:"}:
            return None
        return Path(env_override)

    return get_runtime_home() / "data" / "user" / ".runtime" / "langgraph_checkpoints.sqlite3"


class AsyncCompatibleSqliteSaver(SqliteSaver):
    """Thread-safe SqliteSaver supporting LangGraph async calls across event loops."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        *,
        db_path: str = ":memory:",
        serde: Any | None = None,
    ) -> None:
        super().__init__(conn, serde=serde)
        self.db_path = db_path
        self._closed = False
        self.setup()

    @staticmethod
    def _ensure_ns(config: Any) -> Any:
        if not isinstance(config, Mapping):
            return config
        cfg = dict(config)
        configurable = dict(cfg.get("configurable") or {})
        configurable.setdefault("checkpoint_ns", "")
        cfg["configurable"] = configurable
        return cfg

    async def aget_tuple(self, config: Any) -> CheckpointTuple | None:
        return await asyncio.to_thread(self.get_tuple, self._ensure_ns(config))

    async def aput(
        self,
        config: Any,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> Any:
        return await asyncio.to_thread(
            self.put, self._ensure_ns(config), checkpoint, metadata, new_versions
        )

    async def aput_writes(
        self,
        config: Any,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        await asyncio.to_thread(
            self.put_writes, self._ensure_ns(config), writes, task_id, task_path
        )

    async def alist(
        self,
        config: Any | None,
        *,
        filter: dict[str, Any] | None = None,
        before: Any | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[CheckpointTuple]:
        rows = await asyncio.to_thread(
            lambda: list(self.list(config, filter=filter, before=before, limit=limit))
        )
        for row in rows:
            yield row

    async def adelete_thread(self, thread_id: str) -> None:
        await asyncio.to_thread(self.delete_thread, thread_id)

    def close(self) -> None:
        """Close the underlying SQLite connection idempotently."""
        with self.lock:
            if not self._closed:
                self._closed = True
                self.conn.close()


def create_memory_checkpointer() -> MemorySaver:
    """Create a fresh in-memory LangGraph checkpointer (checkpoint-safe default)."""
    return MemorySaver()


def create_sqlite_checkpointer(
    db_path: str | Path | None = None,
) -> AsyncCompatibleSqliteSaver:
    """Create a WAL-mode SQLite checkpointer safe for concurrent async graph runs."""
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
    return AsyncCompatibleSqliteSaver(conn, db_path=target)


def create_default_checkpointer(db_path: str | Path | None = None) -> Any:
    """Create the default LangGraph checkpointer (durable SQLite unless overridden)."""
    resolved = resolve_checkpoint_db_path(db_path)
    if resolved is None:
        return create_memory_checkpointer()
    return create_sqlite_checkpointer(resolved)


def describe_checkpointer(checkpointer: Any) -> dict[str, Any]:
    """Return structured metadata describing an active LangGraph checkpointer."""
    db_path = getattr(checkpointer, "db_path", None)
    is_sqlite = isinstance(checkpointer, SqliteSaver)
    return {
        "backend": type(checkpointer).__name__,
        "persistent": bool(is_sqlite and db_path and str(db_path) != ":memory:"),
        "db_path": str(db_path) if isinstance(db_path, (str, Path)) else None,
    }


def thread_config(
    session_id: str,
    *,
    configurable_extras: Mapping[str, Any] | None = None,
    recursion_limit: int = 16,
) -> dict[str, Any]:
    """Build a canonical LangGraph RunnableConfig for one session thread."""
    configurable: dict[str, Any] = {"thread_id": session_id or "default"}
    if configurable_extras:
        configurable.update(configurable_extras)
    return {
        "configurable": configurable,
        "recursion_limit": max(8, int(recursion_limit)),
    }
