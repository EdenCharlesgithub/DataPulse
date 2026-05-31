import sqlite3
import os
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitor.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def create_tables():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline_name TEXT NOT NULL,
                run_timestamp TEXT NOT NULL,
                row_count INTEGER,
                status TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS alert_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline_name TEXT NOT NULL,
                check_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                fired_at TEXT NOT NULL
            )
        """)


def log_run(pipeline_name, row_count, status):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO pipeline_runs (pipeline_name, run_timestamp, row_count, status) VALUES (?, ?, ?, ?)",
            (pipeline_name, _now().isoformat(), row_count, status),
        )


def get_last_run_time(pipeline_name):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT run_timestamp FROM pipeline_runs WHERE pipeline_name = ? ORDER BY run_timestamp DESC LIMIT 1",
            (pipeline_name,),
        ).fetchone()
    if row:
        return datetime.fromisoformat(row["run_timestamp"])
    return None


def get_recent_row_counts(pipeline_name, n=10):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT row_count FROM pipeline_runs WHERE pipeline_name = ? ORDER BY run_timestamp DESC LIMIT ?",
            (pipeline_name, n),
        ).fetchall()
    return [r["row_count"] for r in rows]


def log_alert(pipeline_name, check_type, severity, message):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO alert_history (pipeline_name, check_type, severity, message, fired_at) VALUES (?, ?, ?, ?, ?)",
            (pipeline_name, check_type, severity, message, _now().isoformat()),
        )


def was_alerted_recently(pipeline_name, check_type, cooldown_minutes):
    with get_conn() as conn:
        row = conn.execute(
            """SELECT fired_at FROM alert_history
               WHERE pipeline_name = ? AND check_type = ?
               ORDER BY fired_at DESC LIMIT 1""",
            (pipeline_name, check_type),
        ).fetchone()
    if not row:
        return False
    last = datetime.fromisoformat(row["fired_at"])
    elapsed = (_now() - last).total_seconds() / 60
    return elapsed < cooldown_minutes


def get_recent_alerts(limit=20):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM alert_history ORDER BY fired_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_pipeline_status():
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT pipeline_name, run_timestamp, row_count, status
            FROM pipeline_runs
            WHERE id IN (
                SELECT MAX(id) FROM pipeline_runs GROUP BY pipeline_name
            )
        """).fetchall()
    return {r["pipeline_name"]: dict(r) for r in rows}


def get_run_history(pipeline_name, n=15):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT run_timestamp, row_count FROM pipeline_runs WHERE pipeline_name = ? ORDER BY run_timestamp DESC LIMIT ?",
            (pipeline_name, n),
        ).fetchall()
    return [dict(r) for r in rows]
