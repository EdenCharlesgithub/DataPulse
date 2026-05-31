"""
Tests for pipelines.py — verifies that each pipeline produces correct
output shape and that every failure mode modifies data as expected.
"""
import pytest
import pandas as pd
import numpy as np
from unittest.mock import patch
import sys, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def mock_db_log(tmp_path):
    """Prevent pipeline tests from writing to the real DB."""
    with patch("database.log_run"):
        yield


# ── OrdersPipeline ────────────────────────────────────────────────────────────

class TestOrdersPipeline:

    def test_normal_run_returns_dataframe(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run()
        assert isinstance(df, pd.DataFrame)

    def test_normal_run_row_count(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run()
        assert len(df) == 300

    def test_normal_run_required_columns(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run()
        required = ["order_id", "customer_id", "order_status", "payment_value"]
        for col in required:
            assert col in df.columns, f"Missing column: {col}"

    def test_normal_run_no_unexpected_nulls(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run()
        assert df["order_id"].isnull().sum() == 0
        assert df["customer_id"].isnull().sum() == 0

    def test_null_spike_injects_nulls(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run(failure_mode="null_spike")
        null_pct = df["payment_value"].isnull().mean() * 100
        assert null_pct > 30, f"Expected >30% nulls, got {null_pct:.1f}%"

    def test_null_spike_preserves_row_count(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run(failure_mode="null_spike")
        assert len(df) == 300

    def test_row_drop_reduces_rows(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run(failure_mode="row_drop")
        assert len(df) < 100, f"Expected <100 rows after drop, got {len(df)}"

    def test_row_drop_preserves_schema(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run(failure_mode="row_drop")
        assert "order_id" in df.columns
        assert "customer_id" in df.columns

    def test_schema_change_removes_column(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run(failure_mode="schema_change")
        assert "customer_id" not in df.columns

    def test_schema_change_preserves_other_columns(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run(failure_mode="schema_change")
        assert "order_id" in df.columns
        assert "payment_value" in df.columns

    def test_none_failure_mode_same_as_normal(self):
        from pipelines import OrdersPipeline
        df = OrdersPipeline().run(failure_mode=None)
        assert len(df) == 300
        assert "customer_id" in df.columns


# ── ProductsPipeline ──────────────────────────────────────────────────────────

class TestProductsPipeline:

    def test_normal_run_row_count(self):
        from pipelines import ProductsPipeline
        df = ProductsPipeline().run()
        assert len(df) == 200

    def test_normal_run_required_columns(self):
        from pipelines import ProductsPipeline
        df = ProductsPipeline().run()
        for col in ["product_id", "product_category_name", "product_weight_g", "price"]:
            assert col in df.columns

    def test_null_spike_on_category(self):
        from pipelines import ProductsPipeline
        df = ProductsPipeline().run(failure_mode="null_spike")
        null_pct = df["product_category_name"].isnull().mean() * 100
        assert null_pct > 30

    def test_row_drop_reduces_rows(self):
        from pipelines import ProductsPipeline
        df = ProductsPipeline().run(failure_mode="row_drop")
        assert len(df) < 50

    def test_schema_change_removes_weight(self):
        from pipelines import ProductsPipeline
        df = ProductsPipeline().run(failure_mode="schema_change")
        assert "product_weight_g" not in df.columns

    def test_schema_change_keeps_other_columns(self):
        from pipelines import ProductsPipeline
        df = ProductsPipeline().run(failure_mode="schema_change")
        assert "product_id" in df.columns
        assert "price" in df.columns


# ── ReviewsPipeline ───────────────────────────────────────────────────────────

class TestReviewsPipeline:

    def test_normal_run_row_count(self):
        from pipelines import ReviewsPipeline
        df = ReviewsPipeline().run()
        assert len(df) == 300

    def test_normal_run_required_columns(self):
        from pipelines import ReviewsPipeline
        df = ReviewsPipeline().run()
        for col in ["review_id", "order_id", "review_score", "review_creation_date"]:
            assert col in df.columns

    def test_review_score_no_nulls_in_normal_run(self):
        from pipelines import ReviewsPipeline
        df = ReviewsPipeline().run()
        assert df["review_score"].isnull().sum() == 0

    def test_null_spike_on_review_score(self):
        from pipelines import ReviewsPipeline
        df = ReviewsPipeline().run(failure_mode="null_spike")
        null_pct = df["review_score"].isnull().mean() * 100
        assert null_pct > 30

    def test_row_drop_reduces_rows(self):
        from pipelines import ReviewsPipeline
        df = ReviewsPipeline().run(failure_mode="row_drop")
        assert len(df) < 60

    def test_schema_change_removes_review_score(self):
        from pipelines import ReviewsPipeline
        df = ReviewsPipeline().run(failure_mode="schema_change")
        assert "review_score" not in df.columns

    def test_natural_comment_nulls_not_a_bug(self):
        """review_comment_title is naturally ~87% null — not a pipeline error."""
        from pipelines import ReviewsPipeline
        df = ReviewsPipeline().run()
        null_pct = df["review_comment_title"].isnull().mean() * 100
        assert null_pct > 50, "comment_title should be mostly null in real data"
