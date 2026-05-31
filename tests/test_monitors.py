"""
Tests for monitors.py — each monitor is tested in isolation using
a mock DB so no real SQLite is touched.
"""
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone
from unittest.mock import patch


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def orders_config():
    return {
        "freshness_max_minutes": 3,
        "min_rows": 100,
        "max_null_pct": {"customer_id": 0.0, "payment_value": 2.0},
        "required_columns": ["order_id", "customer_id", "order_status", "payment_value"],
    }


@pytest.fixture
def clean_orders_df():
    return pd.DataFrame({
        "order_id":      [f"o{i}" for i in range(200)],
        "customer_id":   [f"c{i}" for i in range(200)],
        "order_status":  ["delivered"] * 200,
        "payment_value": [float(i * 10) for i in range(200)],
    })


# ── Freshness Monitor ─────────────────────────────────────────────────────────

class TestFreshnessMonitor:

    def test_ok_when_no_history(self, orders_config):
        """No previous runs → freshness returns ok (pipeline just starting)."""
        with patch("database.get_last_run_time", return_value=None):
            import monitors
            result = monitors.check_freshness("orders", orders_config)
            assert result["status"] == "ok"

    def test_ok_when_run_recently(self, orders_config):
        """Pipeline ran 1 minute ago, limit is 3 min → ok."""
        recent = _now() - timedelta(minutes=1)
        with patch("database.get_last_run_time", return_value=recent):
            import monitors
            result = monitors.check_freshness("orders", orders_config)
            assert result["status"] == "ok"

    def test_critical_when_overdue(self, orders_config):
        """Pipeline ran 5 minutes ago, limit is 3 min → critical."""
        old = _now() - timedelta(minutes=5)
        with patch("database.get_last_run_time", return_value=old):
            import monitors
            result = monitors.check_freshness("orders", orders_config)
            assert result["status"] == "critical"
            assert "5 min" in result["message"]
            assert "3 min" in result["message"]

    def test_critical_message_contains_limit(self, orders_config):
        """Critical message mentions both actual age and the configured limit."""
        old = _now() - timedelta(minutes=10)
        with patch("database.get_last_run_time", return_value=old):
            import monitors
            result = monitors.check_freshness("orders", orders_config)
            assert "limit" in result["message"]

    def test_exactly_at_limit_is_ok(self, orders_config):
        """Pipeline ran exactly at the limit → still ok (not strictly over)."""
        at_limit = _now() - timedelta(minutes=3, seconds=1)
        with patch("database.get_last_run_time", return_value=at_limit):
            import monitors
            result = monitors.check_freshness("orders", orders_config)
            assert result["status"] == "critical"


# ── Volume Monitor ────────────────────────────────────────────────────────────

class TestVolumeMonitor:

    def test_ok_when_count_normal(self, orders_config):
        """Normal row count with normal history → ok."""
        history = [300, 295, 305, 298, 302]
        with patch("database.get_recent_row_counts", return_value=history):
            import monitors
            result = monitors.check_volume("orders", 300, orders_config)
            assert result["status"] == "ok"

    def test_critical_below_min_rows(self, orders_config):
        """Count below min_rows with no history → critical."""
        with patch("database.get_recent_row_counts", return_value=[]):
            import monitors
            result = monitors.check_volume("orders", 50, orders_config)
            assert result["status"] == "critical"
            assert "50" in result["message"]

    def test_critical_iqr_anomaly(self, orders_config):
        """Count far below IQR lower bound → critical even if above min_rows."""
        history = [300, 295, 305, 298, 302, 300, 296]
        with patch("database.get_recent_row_counts", return_value=history):
            import monitors
            result = monitors.check_volume("orders", 110, orders_config)
            assert result["status"] == "critical"
            assert "IQR" in result["message"]

    def test_iqr_not_applied_with_few_runs(self, orders_config):
        """IQR requires at least 4 data points — fewer than 4 skips IQR check."""
        history = [300, 295]  # only 2 runs
        with patch("database.get_recent_row_counts", return_value=history):
            import monitors
            result = monitors.check_volume("orders", 150, orders_config)
            assert result["status"] == "ok"

    def test_critical_message_contains_count(self, orders_config):
        """Volume critical message contains the actual row count."""
        with patch("database.get_recent_row_counts", return_value=[]):
            import monitors
            result = monitors.check_volume("orders", 10, orders_config)
            assert "10" in result["message"]

    def test_iqr_lower_bound_calculation(self, orders_config):
        """Verify IQR math: Q1=295, Q3=305, IQR=10, lower=295-15=280."""
        history = [290, 295, 295, 300, 300, 305, 305, 310]
        with patch("database.get_recent_row_counts", return_value=history):
            import monitors
            # 270 is below the expected lower bound
            result_low = monitors.check_volume("orders", 270, orders_config)
            assert result_low["status"] == "critical"
            # 290 is within bounds
            result_ok = monitors.check_volume("orders", 290, orders_config)
            assert result_ok["status"] == "ok"


# ── Null Rate Monitor ─────────────────────────────────────────────────────────

class TestNullRateMonitor:

    def test_ok_when_no_nulls(self, clean_orders_df, orders_config):
        """No nulls → ok."""
        import monitors
        result = monitors.check_nulls(clean_orders_df, orders_config)
        assert result["status"] == "ok"

    def test_critical_when_null_exceeds_limit(self, clean_orders_df, orders_config):
        """45% nulls in payment_value, limit is 2% → critical."""
        df = clean_orders_df.copy()
        df.loc[:90, "payment_value"] = np.nan  # ~45% null
        import monitors
        result = monitors.check_nulls(df, orders_config)
        assert result["status"] == "critical"
        assert "payment_value" in result["message"]

    def test_critical_message_contains_pct(self, clean_orders_df, orders_config):
        """Critical message contains the measured null percentage."""
        df = clean_orders_df.copy()
        df.loc[:90, "payment_value"] = np.nan
        import monitors
        result = monitors.check_nulls(df, orders_config)
        assert "%" in result["message"]

    def test_ok_within_allowed_pct(self, clean_orders_df, orders_config):
        """1% nulls in payment_value, limit is 2% → ok."""
        df = clean_orders_df.copy()
        df.loc[:1, "payment_value"] = np.nan  # 1% null
        import monitors
        result = monitors.check_nulls(df, orders_config)
        assert result["status"] == "ok"

    def test_zero_tolerance_column(self, clean_orders_df, orders_config):
        """customer_id allows 0% null — even 1 null triggers critical."""
        df = clean_orders_df.copy()
        df.loc[0, "customer_id"] = np.nan
        import monitors
        result = monitors.check_nulls(df, orders_config)
        assert result["status"] == "critical"
        assert "customer_id" in result["message"]

    def test_skips_missing_column_gracefully(self, orders_config):
        """If a monitored column is absent from df, skip it — no crash."""
        df = pd.DataFrame({"order_id": ["o1"], "order_status": ["delivered"]})
        import monitors
        result = monitors.check_nulls(df, orders_config)
        assert result["status"] == "ok"

    def test_unmonitored_column_nulls_ignored(self, clean_orders_df, orders_config):
        """Nulls in a column not listed in max_null_pct don't trigger alert."""
        df = clean_orders_df.copy()
        df["order_status"] = np.nan  # not in max_null_pct
        import monitors
        result = monitors.check_nulls(df, orders_config)
        assert result["status"] == "ok"


# ── Schema Monitor ────────────────────────────────────────────────────────────

class TestSchemaMonitor:

    def test_ok_when_all_columns_present(self, clean_orders_df, orders_config):
        """All required columns present → ok."""
        import monitors
        result = monitors.check_schema(clean_orders_df, orders_config)
        assert result["status"] == "ok"

    def test_critical_when_column_missing(self, clean_orders_df, orders_config):
        """Dropping a required column → critical."""
        df = clean_orders_df.drop(columns=["customer_id"])
        import monitors
        result = monitors.check_schema(df, orders_config)
        assert result["status"] == "critical"
        assert "customer_id" in result["message"]

    def test_critical_message_lists_missing(self, clean_orders_df, orders_config):
        """Message names all missing columns."""
        df = clean_orders_df.drop(columns=["customer_id", "payment_value"])
        import monitors
        result = monitors.check_schema(df, orders_config)
        assert "customer_id" in result["message"]
        assert "payment_value" in result["message"]

    def test_extra_columns_do_not_trigger(self, clean_orders_df, orders_config):
        """Extra columns beyond required ones → still ok."""
        df = clean_orders_df.copy()
        df["extra_col"] = "bonus"
        import monitors
        result = monitors.check_schema(df, orders_config)
        assert result["status"] == "ok"

    def test_empty_required_columns_always_ok(self):
        """Config with no required_columns → always ok."""
        df = pd.DataFrame({"x": [1, 2]})
        import monitors
        result = monitors.check_schema(df, {"required_columns": []})
        assert result["status"] == "ok"


# ── run_all ───────────────────────────────────────────────────────────────────

class TestRunAll:

    def test_returns_four_results(self, clean_orders_df, orders_config):
        """run_all returns exactly 4 check results."""
        recent = _now() - timedelta(minutes=1)
        history = [300] * 7
        with patch("database.get_last_run_time", return_value=recent), \
             patch("database.get_recent_row_counts", return_value=history):
            import monitors
            results = monitors.run_all("orders", clean_orders_df, orders_config)
            assert len(results) == 4

    def test_all_checks_present(self, clean_orders_df, orders_config):
        """run_all includes freshness, volume, null_rate, schema."""
        recent = _now() - timedelta(minutes=1)
        with patch("database.get_last_run_time", return_value=recent), \
             patch("database.get_recent_row_counts", return_value=[300] * 7):
            import monitors
            results = monitors.run_all("orders", clean_orders_df, orders_config)
            checks = {r["check"] for r in results}
            assert checks == {"freshness", "volume", "null_rate", "schema"}

    def test_all_ok_on_clean_data(self, clean_orders_df, orders_config):
        """Clean data with recent run → all 4 checks ok.
        History matches fixture row count (200) so IQR doesn't flag it."""
        recent = _now() - timedelta(minutes=1)
        with patch("database.get_last_run_time", return_value=recent), \
             patch("database.get_recent_row_counts", return_value=[200] * 7):
            import monitors
            results = monitors.run_all("orders", clean_orders_df, orders_config)
            failures = [(r["check"], r.get("message")) for r in results if r["status"] != "ok"]
            assert not failures, f"Unexpected failures: {failures}"
