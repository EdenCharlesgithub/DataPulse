import numpy as np
from datetime import datetime, timezone
import database as db


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def check_freshness(pipeline_name, config):
    last_run = db.get_last_run_time(pipeline_name)
    if last_run is None:
        return {"status": "ok", "check": "freshness"}
    age_minutes = (_now() - last_run).total_seconds() / 60
    limit = config["freshness_max_minutes"]
    if age_minutes > limit:
        return {
            "status": "critical",
            "check": "freshness",
            "message": f"Last run {age_minutes:.0f} min ago (limit: {limit} min)",
        }
    return {"status": "ok", "check": "freshness"}


def check_volume(pipeline_name, current_count, config):
    min_rows = config["min_rows"]
    history = db.get_recent_row_counts(pipeline_name, n=10)

    if len(history) >= 4:
        q1, q3 = np.percentile(history, [25, 75])
        iqr = q3 - q1
        lower_bound = q1 - 1.5 * iqr
        if current_count < lower_bound:
            return {
                "status": "critical",
                "check": "volume",
                "message": f"Row count {current_count} below IQR lower bound ({lower_bound:.0f})",
            }

    if current_count < min_rows:
        return {
            "status": "critical",
            "check": "volume",
            "message": f"Row count {current_count} below minimum {min_rows}",
        }

    return {"status": "ok", "check": "volume"}


def check_nulls(df, config):
    for col, max_pct in config.get("max_null_pct", {}).items():
        if col not in df.columns:
            continue
        null_pct = df[col].isnull().mean() * 100
        if null_pct > max_pct:
            return {
                "status": "critical",
                "check": "null_rate",
                "message": f"'{col}' is {null_pct:.1f}% null (limit: {max_pct}%)",
            }
    return {"status": "ok", "check": "null_rate"}


def check_schema(df, config):
    required = config.get("required_columns", [])
    missing = set(required) - set(df.columns)
    if missing:
        return {
            "status": "critical",
            "check": "schema",
            "message": f"Missing columns: {', '.join(sorted(missing))}",
        }
    return {"status": "ok", "check": "schema"}


def run_all(pipeline_name, df, config):
    return [
        check_freshness(pipeline_name, config),
        check_volume(pipeline_name, len(df), config),
        check_nulls(df, config),
        check_schema(df, config),
    ]
