# Data Pipeline Monitoring & Alerting Framework
## Architecture Document

---

## Overview

A Python-based data observability system that monitors three real e-commerce data pipelines (sourced from the Brazilian Olist dataset), detects data quality failures using statistical methods, fires email alerts, and displays a live health dashboard.

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        DATA SOURCE                              │
│                                                                 │
│   olist_orders_dataset.csv          (99K rows)                  │
│   olist_order_payments_dataset.csv  (103K rows)                 │
│   olist_customers_dataset.csv       (99K rows)                  │
│   olist_products_dataset.csv        (32K rows)                  │
│   olist_order_items_dataset.csv     (112K rows)                 │
│   olist_order_reviews_dataset.csv   (98K rows)                  │
│   olist_sellers_dataset.csv         (3.6K rows)                 │
└───────────────────────────┬─────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                      PIPELINE LAYER  (pipelines.py)             │
│                                                                 │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────┐  │
│  │  OrdersPipeline  │  │ ProductsPipeline  │  │ReviewsPipeline│ │
│  │                  │  │                  │  │              │  │
│  │ orders +         │  │ products +       │  │ reviews.csv  │  │
│  │ payments +       │  │ order_items      │  │              │  │
│  │ customers        │  │                  │  │ ~300 rows    │  │
│  │                  │  │                  │  │ per batch    │  │
│  │ ~300 rows/batch  │  │ ~200 rows/batch  │  │              │  │
│  └────────┬─────────┘  └────────┬─────────┘  └──────┬───────┘  │
│           │  failure_mode param:│ null_spike /       │          │
│           │  row_drop / schema_change / stale        │          │
└───────────┼────────────────────┼────────────────────┼──────────┘
            │                    │                    │
            ▼                    ▼                    ▼
┌─────────────────────────────────────────────────────────────────┐
│                      MONITOR LAYER  (monitors.py)               │
│                                                                 │
│   ┌─────────────┐  ┌─────────────┐  ┌──────────┐  ┌────────┐  │
│   │  Freshness  │  │   Volume    │  │   Null   │  │ Schema │  │
│   │  Monitor    │  │  Monitor    │  │   Rate   │  │Monitor │  │
│   │             │  │             │  │  Monitor │  │        │  │
│   │ Time since  │  │ IQR-based   │  │ Per-col  │  │Missing │  │
│   │ last run vs │  │ anomaly     │  │ null %   │  │columns │  │
│   │ SLA window  │  │ detection   │  │ vs limit │  │check   │  │
│   └──────┬──────┘  └──────┬──────┘  └────┬─────┘  └───┬────┘  │
│          └────────────────┴───────────────┴────────────┘       │
│                                   │                             │
│                         CheckResult object                      │
│                    {status, message, metric, threshold}         │
└───────────────────────────────────┬─────────────────────────────┘
                                    │
                    ┌───────────────┴───────────────┐
                    │                               │
                    ▼                               ▼
┌───────────────────────────┐     ┌─────────────────────────────┐
│   DATABASE  (database.py) │     │   ALERT LAYER  (alerts.py)  │
│                           │     │                             │
│  SQLite: monitor.db       │     │  • Cooldown check (10 min)  │
│                           │     │  • Gmail SMTP               │
│  pipeline_runs            │     │  • HTML email body with:    │
│  ├─ pipeline_name         │     │    - metric value           │
│  ├─ run_timestamp         │     │    - threshold              │
│  ├─ row_count             │     │    - pipeline name          │
│  └─ status                │     │    - check type             │
│                           │     │                             │
│  alert_history            │     └─────────────────────────────┘
│  ├─ pipeline_name         │
│  ├─ check_type            │
│  ├─ severity              │
│  ├─ message               │
│  └─ fired_at              │
└───────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────────────────────────┐
│                   DASHBOARD  (dashboard/app.py)                  │
│                                                                 │
│   ┌────────────┐  ┌────────────┐  ┌────────────┐               │
│   │🟢 orders   │  │🔴 products │  │🟡 reviews  │  Status Cards │
│   │ 2 min ago  │  │ 8 min ago  │  │ 4 min ago  │               │
│   │ 301 rows   │  │ 45 rows ↓  │  │ 298 rows   │               │
│   └────────────┘  └────────────┘  └────────────┘               │
│                                                                 │
│   Row Count Trend (Plotly line chart — last 20 runs)            │
│                                                                 │
│   Alert Log (table — last 50 alerts)                            │
│                                                                 │
│   Sidebar: Failure Injection Controls                           │
└─────────────────────────────────────────────────────────────────┘
```

---

## Data Flow

```
1. runner.py wakes up every 20 seconds
2. For each pipeline (orders, products, reviews):
   a. Load CSVs into memory (cached after first read)
   b. Merge relevant tables (e.g. orders + payments + customers)
   c. Sample a random batch (~300 rows for orders/reviews, ~200 for products)
   d. Apply failure_mode if injected from dashboard (except "stale", handled in runner)
   e. Log run to pipeline_runs table
3. Run all 4 monitors against the batch DataFrame
4. For each non-OK result:
   a. Check cooldown — if same pipeline+check alerted in last 10 min, skip
   b. Otherwise log to alert_history table and send email alert
5. Streamlit dashboard reads from SQLite and auto-refreshes every 5 seconds
```

---

## The 4 Monitors Explained

### 1. Freshness Monitor
Checks how long ago the pipeline last successfully ran.
- **Source**: `pipeline_runs` table in SQLite
- **Logic**: `age_minutes = (now - last_run_timestamp) / 60`
- **Fires when**: age exceeds the SLA window defined in `config.yaml`
- **Real-world analogy**: Like checking if your daily report arrived by 9am

### 2. Volume Monitor (IQR-Based)
Detects abnormal row count drops using statistical anomaly detection.
- **Source**: last 10 run row counts from `pipeline_runs`
- **Logic**:
  ```
  Q1, Q3 = 25th and 75th percentile of recent counts
  IQR = Q3 - Q1
  lower_bound = Q1 - 1.5 × IQR
  ALERT if current_count < lower_bound
  ```
- **Why IQR over a fixed minimum**: Adapts to natural variance in the data (e.g. fewer weekend orders). A fixed threshold would false-alarm constantly.

### 3. Null Rate Monitor
Checks if critical columns are filling with unexpected null values.
- **Source**: the batch DataFrame
- **Logic**: `null_pct = df[col].isnull().mean() × 100`
- **Fires when**: null % exceeds the per-column limit in `config.yaml`
- **Real-world analogy**: Revenue column going 40% null means financial reports will be wrong

### 4. Schema Monitor
Checks if expected columns are still present in the data.
- **Source**: the batch DataFrame column list
- **Logic**: `missing = set(required_columns) - set(df.columns)`
- **Fires when**: any required column is missing
- **Real-world analogy**: Upstream team renames a column, silently breaking all downstream queries

---

## Failure Modes (for Demo)

| Mode | What It Simulates | Which Monitor Catches It |
|------|------------------|--------------------------|
| `null_spike` | 45% of a key column randomly set to null | Null Rate Monitor |
| `row_drop` | Only 12% of rows survive (88% dropped) | Volume Monitor (IQR) |
| `schema_change` | A required column dropped | Schema Monitor |
| `stale` | Pipeline skips its run entirely (handled in runner.py) | Freshness Monitor |
| `normal` | Clean data, no issues | All pass |

---

## Tech Stack

| Component | Tool | Why |
|-----------|------|-----|
| Data | Olist CSV files (real e-commerce) | Real missing values, realistic structure |
| Processing | pandas | Industry standard for tabular data |
| Anomaly detection | numpy (IQR) | Simple, robust, no ML needed |
| Storage | SQLite | Zero-config, ships with Python |
| Alerting | smtplib (Gmail) | No external services needed |
| Dashboard | Streamlit | Python-native, fast to build |
| Charts | Plotly | Interactive, professional-looking |
| Config | PyYAML | Human-readable, version-controllable |

---

## Project File Map

```
Datapipeline/
├── ARCHITECTURE.md          ← this file
├── config.yaml              ← monitoring thresholds per pipeline
├── database.py              ← SQLite helpers (2 tables)
├── pipelines.py             ← 3 pipeline classes, CSV loading, failure injection
├── monitors.py              ← 4 monitor functions, returns CheckResult
├── alerts.py                ← email sender with cooldown logic
├── runner.py                ← main loop, orchestrates everything
├── dashboard/
│   └── app.py               ← Streamlit dashboard
├── data/
│   ├── olist_orders_dataset.csv
│   ├── olist_order_payments_dataset.csv
│   ├── olist_customers_dataset.csv
│   ├── olist_products_dataset.csv
│   ├── olist_order_items_dataset.csv
│   ├── olist_order_reviews_dataset.csv
│   └── olist_sellers_dataset.csv
├── .env                     ← email credentials (not committed to git)
└── requirements.txt
```

---

## How to Run

```bash
# Terminal 1 — start the monitoring loop
python runner.py

# Terminal 2 — start the dashboard
streamlit run dashboard/app.py
```

Open `http://localhost:8501` in your browser.

---

## Key Design Decisions

**Why batch sampling from a static CSV?**
The Olist dataset is historical, not live. Sampling a random 300-row batch each cycle simulates an incremental pipeline load (like a Kafka consumer or a scheduled SQL query pulling new records). This lets us demonstrate real monitoring behavior without needing a live database.

**Why SQLite instead of a real database?**
SQLite ships with Python, requires zero configuration, and is sufficient for storing hundreds of pipeline run records. The `database.py` module uses the repository pattern, so swapping to PostgreSQL would be a one-file change.

**Why IQR for volume anomaly detection?**
Row counts have natural variance — orders spike on weekdays and drop on weekends. A fixed minimum row threshold would generate false alerts constantly. IQR compares the current count against recent history and only flags genuine outliers.

**Why a 10-minute alert cooldown?**
Without cooldown, a stuck pipeline would send one email per monitoring cycle (every 20 seconds), creating alert fatigue. The cooldown ensures the on-call team gets one alert per incident, not hundreds — the same pattern used by PagerDuty and Grafana.
