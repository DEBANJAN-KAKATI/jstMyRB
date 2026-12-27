"""SQLite storage: the vault and its history, job applications, AI usage and AI response cache."""
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional

from path_utils import get_writable_dir

DB_PATH = os.path.join(get_writable_dir("data"), "resume_agent.db")
KEEP_VERSIONS = 40

SCHEMA = """
CREATE TABLE IF NOT EXISTS profile_store (id TEXT PRIMARY KEY, data_json TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vault_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, diff_json TEXT NOT NULL, timestamp TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS job_applications (
    id TEXT PRIMARY KEY, company TEXT NOT NULL, role TEXT NOT NULL, stage TEXT NOT NULL DEFAULT 'Applied', jd_snapshot TEXT, jd_parsed_json TEXT,
    resume_version_id TEXT, cover_letter_text TEXT, ats_score REAL DEFAULT 0, notes TEXT, next_action_date TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS api_usage_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, model TEXT NOT NULL, tokens_in INTEGER DEFAULT 0, tokens_out INTEGER DEFAULT 0,
    estimated_cost_usd REAL DEFAULT 0.0, purpose TEXT, timestamp TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ai_cache (cache_key TEXT PRIMARY KEY, response_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS saved_resumes (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, state_json TEXT NOT NULL, summary_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
"""
# Columns added after the first release; older databases get them on start.
ADDED_COLUMNS = {"job_applications": {"resume_json": "TEXT", "furthest_stage": "TEXT", "job_url": "TEXT"}}
APPLICATION_FIELDS = ("company", "role", "stage", "jd_snapshot", "cover_letter_text", "ats_score", "notes", "next_action_date", "resume_json", "furthest_stage", "job_url")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DB_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            for table, columns in ADDED_COLUMNS.items():
                present = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
                for name, kind in columns.items():
                    if name not in present:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Commit on success, roll back on error, and always close."""
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # -- vault ------------------------------------------------------------
    def load_profile(self) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT data_json FROM profile_store WHERE id = 'master_profile'").fetchone()
        return json.loads(row["data_json"]) if row else {}

    def save_profile(self, data: Dict[str, Any], reason: str = "Edited") -> None:
        """Save the vault, keeping the version it replaces so the change can be undone."""
        now, text = _now(), json.dumps(data, ensure_ascii=False)
        with self._connect() as conn:
            old = conn.execute("SELECT data_json FROM profile_store WHERE id = 'master_profile'").fetchone()
            if old and old["data_json"] != text:
                conn.execute("INSERT INTO vault_versions (entity_type, entity_id, diff_json, timestamp) VALUES ('snapshot', ?, ?, ?)", (reason, old["data_json"], now))
                conn.execute("DELETE FROM vault_versions WHERE id NOT IN (SELECT id FROM vault_versions ORDER BY id DESC LIMIT ?)", (KEEP_VERSIONS,))
            conn.execute(
                "INSERT INTO profile_store (id, data_json, updated_at) VALUES ('master_profile', ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET data_json = excluded.data_json, updated_at = excluded.updated_at", (text, now))

    def get_versions(self) -> List[Dict[str, Any]]:
        """Earlier vaults, newest first. "reason" is the change that replaced each one."""
        with self._connect() as conn:
            rows = conn.execute("SELECT id, entity_id AS reason, timestamp FROM vault_versions WHERE entity_type = 'snapshot' ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]

    def get_version(self, version_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT diff_json FROM vault_versions WHERE id = ? AND entity_type = 'snapshot'", (version_id,)).fetchone()
        return json.loads(row["diff_json"]) if row else None

    # -- job applications --------------------------------------------------
    def get_applications(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM job_applications ORDER BY updated_at DESC, rowid DESC")]

    def get_application(self, app_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM job_applications WHERE id = ?", (app_id,)).fetchone()
        return dict(row) if row else None

    def find_application(self, company: str, role: str) -> Optional[Dict[str, Any]]:
        def key(value: str) -> str:
            return " ".join(value.lower().split())
        return next((a for a in self.get_applications() if key(a["company"]) == key(company) and key(a["role"]) == key(role)), None)

    def save_application(self, fields: Dict[str, Any], app_id: Optional[str] = None) -> str:
        """Create an application, or change only the given fields of an existing one."""
        values = {k: v for k, v in fields.items() if k in APPLICATION_FIELDS}
        values["updated_at"] = _now()
        with self._connect() as conn:
            if app_id:
                conn.execute(f"UPDATE job_applications SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ?", (*values.values(), app_id))
            else:
                app_id = f"app_{uuid.uuid4().hex[:12]}"
                values.update(id=app_id, created_at=values["updated_at"])
                conn.execute(f"INSERT INTO job_applications ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", tuple(values.values()))
        return app_id

    def delete_application(self, app_id: str) -> bool:
        with self._connect() as conn:
            return conn.execute("DELETE FROM job_applications WHERE id = ?", (app_id,)).rowcount > 0

    # -- saved resumes -------------------------------------------------------
    def get_resumes(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT id, name, summary_json, created_at, updated_at FROM saved_resumes ORDER BY updated_at DESC, rowid DESC").fetchall()
        return [{**json.loads(row["summary_json"]), **{k: row[k] for k in ("id", "name", "created_at", "updated_at")}} for row in rows]

    def get_resume(self, resume_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM saved_resumes WHERE id = ?", (resume_id,)).fetchone()
        return {"id": row["id"], "name": row["name"], "state": json.loads(row["state_json"]), "summary": json.loads(row["summary_json"])} if row else None

    def save_resume(self, name: str, state: Dict[str, Any], summary: Dict[str, Any], resume_id: Optional[str] = None) -> str:
        now, values = _now(), (name, json.dumps(state, ensure_ascii=False), json.dumps(summary, ensure_ascii=False))
        with self._connect() as conn:
            if resume_id and conn.execute("UPDATE saved_resumes SET name = ?, state_json = ?, summary_json = ?, updated_at = ? WHERE id = ?", (*values, now, resume_id)).rowcount:
                return resume_id
            resume_id = f"res_{uuid.uuid4().hex[:12]}"
            conn.execute("INSERT INTO saved_resumes (id, name, state_json, summary_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)", (resume_id, *values, now, now))
        return resume_id

    def delete_resume(self, resume_id: str) -> bool:
        with self._connect() as conn:
            return conn.execute("DELETE FROM saved_resumes WHERE id = ?", (resume_id,)).rowcount > 0

    # -- full backup -----------------------------------------------------------
    def export_work(self) -> Dict[str, List[Dict[str, Any]]]:
        return {"applications": self.get_applications(), "resumes": [r for r in (self.get_resume(row["id"]) for row in self.get_resumes()) if r]}

    def restore_work(self, data: Dict[str, Any]) -> Dict[str, int]:
        """Bring back applications and saved resumes from a backup. What is already here is never overwritten."""
        added = {"applications": 0, "resumes": 0}
        columns = ("id", "created_at", "updated_at", *APPLICATION_FIELDS)
        with self._connect() as conn:
            for row in data.get("applications") or []:
                if isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k] for k in ("id", "company", "role", "stage")):
                    values = {k: row[k] for k in columns if isinstance(row.get(k), (str, int, float))}
                    values.setdefault("created_at", _now())
                    values.setdefault("updated_at", _now())
                    added["applications"] += conn.execute(
                        f"INSERT OR IGNORE INTO job_applications ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", tuple(values.values())).rowcount
            for row in data.get("resumes") or []:
                if isinstance(row, dict) and isinstance(row.get("id"), str) and isinstance(row.get("name"), str) and isinstance(row.get("state"), dict):
                    summary = row.get("summary") if isinstance(row.get("summary"), dict) else {}
                    added["resumes"] += conn.execute(
                        "INSERT OR IGNORE INTO saved_resumes (id, name, state_json, summary_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (row["id"], row["name"], json.dumps(row["state"], ensure_ascii=False), json.dumps(summary, ensure_ascii=False), _now(), _now())).rowcount
        return added

    # -- AI usage and cache -------------------------------------------------
    def log_api_usage(self, provider: str, model: str, tokens_in: int, tokens_out: int, purpose: str = "") -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO api_usage_log (provider, model, tokens_in, tokens_out, purpose, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                         (provider, model, tokens_in, tokens_out, purpose, _now()))

    def get_api_usage(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(row) for row in conn.execute(
                "SELECT provider, model, SUM(tokens_in) AS tokens_in, SUM(tokens_out) AS tokens_out, COUNT(*) AS calls FROM api_usage_log GROUP BY provider, model")]

    def get_cache(self, key: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT response_json FROM ai_cache WHERE cache_key = ?", (key,)).fetchone()
        try:
            return json.loads(row["response_json"]) if row else None
        except ValueError:
            return None

    def set_cache(self, key: str, data: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO ai_cache (cache_key, response_json, created_at) VALUES (?, ?, ?) "
                         "ON CONFLICT(cache_key) DO UPDATE SET response_json = excluded.response_json, created_at = excluded.created_at", (key, json.dumps(data), _now()))


db = Database()
