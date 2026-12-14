"""Shared FastAPI dependency providers."""

from __future__ import annotations

from functools import lru_cache

from app.api.execution_manager import ExecutionManager
from app.storage.sqlite_store import SQLiteHistoryStore


@lru_cache
def get_history_store() -> SQLiteHistoryStore:
    """Return singleton SQLite history store."""
    return SQLiteHistoryStore()


@lru_cache
def get_execution_manager() -> ExecutionManager:
    """Return singleton LangGraph ExecutionManager."""
    return ExecutionManager(history_store=get_history_store())
