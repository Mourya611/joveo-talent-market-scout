"""SQLite persistence for analysis run history and saved JSON/Markdown reports."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

from app.config import get_settings


class SQLiteHistoryStore:
    """Lightweight SQLite store for completed and active analysis runs."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or get_settings().sqlite_db_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS analysis_runs (
                    thread_id TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    location TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    jobs_analyzed INTEGER DEFAULT 0,
                    hiring_outlook TEXT,
                    demo_mode INTEGER DEFAULT 0,
                    report_json TEXT,
                    report_markdown TEXT,
                    jobs_json TEXT
                )
                """
            )
            conn.commit()

    def upsert_run(
        self,
        thread_id: str,
        role: str,
        location: str,
        status: str,
        timestamp: str,
        jobs_analyzed: int = 0,
        hiring_outlook: Optional[str] = None,
        demo_mode: bool = False,
        report_json: Optional[dict[str, Any]] = None,
        report_markdown: Optional[str] = None,
        jobs_list: Optional[list[dict[str, Any]]] = None,
    ) -> None:
        """Insert or update an analysis run record."""
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT created_at FROM analysis_runs WHERE thread_id = ?", (thread_id,)
            ).fetchone()
            created_at = existing["created_at"] if existing else timestamp

            conn.execute(
                """
                INSERT INTO analysis_runs (
                    thread_id, role, location, status, created_at, updated_at,
                    jobs_analyzed, hiring_outlook, demo_mode, report_json, report_markdown, jobs_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    role=excluded.role,
                    location=excluded.location,
                    status=excluded.status,
                    updated_at=excluded.updated_at,
                    jobs_analyzed=excluded.jobs_analyzed,
                    hiring_outlook=COALESCE(excluded.hiring_outlook, analysis_runs.hiring_outlook),
                    demo_mode=excluded.demo_mode,
                    report_json=COALESCE(excluded.report_json, analysis_runs.report_json),
                    report_markdown=COALESCE(excluded.report_markdown, analysis_runs.report_markdown),
                    jobs_json=COALESCE(excluded.jobs_json, analysis_runs.jobs_json)
                """,
                (
                    thread_id,
                    role,
                    location,
                    status,
                    created_at,
                    timestamp,
                    jobs_analyzed,
                    hiring_outlook,
                    1 if demo_mode else 0,
                    json.dumps(report_json) if report_json is not None else None,
                    report_markdown,
                    json.dumps(jobs_list) if jobs_list is not None else None,
                ),
            )
            conn.commit()

    def list_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return recent runs ordered by updated_at descending."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT thread_id, role, location, status, created_at, updated_at,
                       jobs_analyzed, hiring_outlook, demo_mode
                FROM analysis_runs
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [
                {
                    "thread_id": r["thread_id"],
                    "role": r["role"],
                    "location": r["location"],
                    "status": r["status"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "jobs_analyzed": r["jobs_analyzed"],
                    "hiring_outlook": r["hiring_outlook"],
                    "demo_mode": bool(r["demo_mode"]),
                }
                for r in rows
            ]

    def get_run(self, thread_id: str) -> Optional[dict[str, Any]]:
        """Fetch full stored run including report and jobs JSON."""
        with self._connect() as conn:
            r = conn.execute(
                "SELECT * FROM analysis_runs WHERE thread_id = ?", (thread_id,)
            ).fetchone()
            if not r:
                return None
            return {
                "thread_id": r["thread_id"],
                "role": r["role"],
                "location": r["location"],
                "status": r["status"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
                "jobs_analyzed": r["jobs_analyzed"],
                "hiring_outlook": r["hiring_outlook"],
                "demo_mode": bool(r["demo_mode"]),
                "report": json.loads(r["report_json"]) if r["report_json"] else None,
                "report_markdown": r["report_markdown"],
                "jobs": json.loads(r["jobs_json"]) if r["jobs_json"] else [],
            }
