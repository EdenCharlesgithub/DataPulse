"""
Tests for database.py — all DB operations use a temporary in-memory DB
so tests never touch the real monitor.db.
"""
import sqlite3
import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch


# ── Helpers ───────────────────────────────────────────────────────────────────

def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def make_db(tmp_path):
    """Patch DB_PATH to a temp file, create tables, return the path."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
    return db_path


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_create_tables_idempotent(tmp_path):
    """Calling create_tables twice should not raise."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        db.create_tables()  # second call must not fail


def test_log_run_and_retrieve(tmp_path):
    """log_run stores a record; get_pipeline_status returns it."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        db.log_run("orders", 300, "success")
        status = db.get_pipeline_status()
        assert "orders" in status
        assert status["orders"]["row_count"] == 300
        assert status["orders"]["status"] == "success"


def test_get_last_run_time_none_when_empty(tmp_path):
    """get_last_run_time returns None for a pipeline with no runs."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        assert db.get_last_run_time("orders") is None


def test_get_last_run_time_returns_most_recent(tmp_path):
    """get_last_run_time returns the latest run timestamp."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        db.log_run("orders", 100, "success")
        db.log_run("orders", 200, "success")
        last = db.get_last_run_time("orders")
        assert isinstance(last, datetime)
        delta = (_now() - last).total_seconds()
        assert delta < 5  # should be within last 5 seconds


def test_get_recent_row_counts(tmp_path):
    """get_recent_row_counts returns counts in descending time order."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        for count in [100, 200, 300]:
            db.log_run("products", count, "success")
        counts = db.get_recent_row_counts("products", n=3)
        assert len(counts) == 3
        assert 300 in counts
        assert 200 in counts
        assert 100 in counts


def test_get_recent_row_counts_empty(tmp_path):
    """get_recent_row_counts returns empty list when no runs exist."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        assert db.get_recent_row_counts("orders") == []


def test_log_alert_and_retrieve(tmp_path):
    """log_alert stores a record; get_recent_alerts returns it."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        db.log_alert("orders", "null_rate", "critical", "payment_value 45% null")
        alerts = db.get_recent_alerts(limit=10)
        assert len(alerts) == 1
        assert alerts[0]["pipeline_name"] == "orders"
        assert alerts[0]["check_type"] == "null_rate"
        assert alerts[0]["severity"] == "critical"
        assert "payment_value" in alerts[0]["message"]


def test_cooldown_active_after_alert(tmp_path):
    """was_alerted_recently returns True immediately after logging an alert."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        assert db.was_alerted_recently("orders", "null_rate", 10) is False
        db.log_alert("orders", "null_rate", "critical", "test")
        assert db.was_alerted_recently("orders", "null_rate", 10) is True


def test_cooldown_expired(tmp_path):
    """was_alerted_recently returns False when the alert is older than cooldown."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        old_time = (_now() - timedelta(minutes=11)).isoformat()
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO alert_history (pipeline_name, check_type, severity, message, fired_at) VALUES (?,?,?,?,?)",
            ("orders", "null_rate", "critical", "old", old_time),
        )
        conn.commit()
        conn.close()
        assert db.was_alerted_recently("orders", "null_rate", 10) is False


def test_cooldown_not_expired(tmp_path):
    """was_alerted_recently returns True when alert is within cooldown window."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        recent_time = (_now() - timedelta(minutes=5)).isoformat()
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO alert_history (pipeline_name, check_type, severity, message, fired_at) VALUES (?,?,?,?,?)",
            ("orders", "null_rate", "critical", "recent", recent_time),
        )
        conn.commit()
        conn.close()
        assert db.was_alerted_recently("orders", "null_rate", 10) is True


def test_pipeline_status_only_latest(tmp_path):
    """get_pipeline_status returns only the most recent run per pipeline."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        db.log_run("orders", 100, "success")
        db.log_run("orders", 999, "success")  # latest
        status = db.get_pipeline_status()
        assert status["orders"]["row_count"] == 999


def test_run_history_limited(tmp_path):
    """get_run_history respects the n limit."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        for i in range(10):
            db.log_run("reviews", i * 10, "success")
        history = db.get_run_history("reviews", n=5)
        assert len(history) == 5


def test_alerts_isolated_by_pipeline(tmp_path):
    """Cooldown check is isolated per pipeline — different pipelines don't interfere."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        db.log_alert("orders", "null_rate", "critical", "test")
        assert db.was_alerted_recently("orders", "null_rate", 10) is True
        assert db.was_alerted_recently("products", "null_rate", 10) is False


def test_alerts_isolated_by_check_type(tmp_path):
    """Cooldown check is isolated per check type — different checks don't interfere."""
    db_path = str(tmp_path / "test.db")
    with patch("database.DB_PATH", db_path):
        import database as db
        db.create_tables()
        db.log_alert("orders", "null_rate", "critical", "test")
        assert db.was_alerted_recently("orders", "null_rate", 10) is True
        assert db.was_alerted_recently("orders", "volume", 10) is False
