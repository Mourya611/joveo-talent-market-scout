"""LangGraph checkpointer (MemorySaver) and cross-run preference memory (InMemoryStore)."""

from __future__ import annotations

from typing import Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore


# Shared in-process checkpointer for thread-scoped pause/resume via interrupt() + Command(resume=...)
MEMORY_SAVER = MemorySaver()

# Shared LangGraph Store for long-term user preferences (e.g., preferred currency across runs)
PREFERENCE_STORE = InMemoryStore()


def get_user_preferences(user_id: str) -> dict[str, str]:
    """Retrieve persisted user preferences such as currency from LangGraph Store."""
    if not user_id:
        return {}
    item = PREFERENCE_STORE.get(("user_preferences", user_id), "defaults")
    if item and isinstance(item.value, dict):
        return dict(item.value)
    return {}


def save_user_preferences(
    user_id: str,
    currency: Optional[str] = None,
    work_mode: Optional[str] = None,
) -> None:
    """Persist user preferences across runs in LangGraph Store."""
    if not user_id:
        return
    current = get_user_preferences(user_id)
    if currency:
        current["currency"] = currency.upper()
    if work_mode:
        current["work_mode"] = work_mode
    if current:
        PREFERENCE_STORE.put(("user_preferences", user_id), "defaults", current)
