# Data Pipeline Monitoring & Alerting Framework

A Python-based data observability system that monitors real e-commerce pipelines, detects data quality failures using statistical methods, fires email alerts, and displays a live health dashboard.

Built using the **Brazilian Olist E-Commerce dataset** — real transactional data from a Brazilian marketplace with 100K+ orders.

---

## What It Does

Every 20 seconds, three data pipelines pull a fresh batch of real data. Four monitors automatically check each batch for common failure types. If something breaks, an alert is logged and an email is sent. A live Streamlit dashboard shows the health of all pipelines in real time.

```
CSV Data  →  Pipeline runs every 20s  →  4 Monitors check the batch
                                               ↓ (if failure found)
                                         Alert logged to DB + Email sent
                                               ↓
                                         Dashboard updates automatically (every 5s)
```

---

## The 3 Pipelines

| Pipeline | Data Source | What It Represents |
|---|---|---|
| `orders` | orders + payments + customers CSVs | Sales transactions and payments coming in |
| `products` | products + order items CSVs | Product catalog and pricing updates |
| `reviews` | reviews CSV | Customer reviews being submitted |

Each pipeline samples a random batch per run from the real dataset, simulating an incremental data load (`orders` and `reviews` sample up to 300 rows; `products` samples up to 200 rows).

---

## The 4 Monitors

| Monitor | What It Checks | Fires When |
|---|---|---|
| **Freshness** | Time since last pipeline run | Pipeline hasn't run within the SLA window |
| **Volume** | Row count vs historical baseline | Count drops abnormally low (IQR method) |
| **Null Rate** | % of nulls in critical columns | Key column exceeds allowed null threshold |
| **Schema** | Required columns present | An expected column is missing |

### Why IQR for volume detection?
A fixed minimum row count would false-alarm constantly due to natural variance in real data. The IQR (Interquartile Range) method compares the current count against recent history and only flags statistically abnormal drops — the same approach used by tools like Great Expectations.

---

## Project Structure

```
Datapipeline/
├── config.yaml          # Thresholds and SLA rules per pipeline
├── database.py          # SQLite read/write (2 tables)
├── pipelines.py         # 3 pipeline classes with failure injection
├── monitors.py          # 4 monitor functions
├── alerts.py            # Email alerting with cooldown logic
├── runner.py            # Main loop — runs every 45 seconds
├── dashboard/
│   └── app.py           # Streamlit live dashboard
├── data/
│   ├── olist_orders_dataset.csv
│   ├── olist_order_payments_dataset.csv
│   ├── olist_customers_dataset.csv
│   ├── olist_products_dataset.csv
│   ├── olist_order_items_dataset.csv
│   ├── olist_order_reviews_dataset.csv
│   └── olist_sellers_dataset.csv
├── .env                 # Email credentials (not committed)
├── .env.example         # Template for email setup
├── requirements.txt
└── ARCHITECTURE.md      # Full system architecture diagram
```

---

## Setup

**1. Install dependencies**
```bash
pip install -r requirements.txt
```

**2. Download the dataset**

Download from [Kaggle — Brazilian E-Commerce by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and place all CSV files in the `data/` folder.

**3. Configure email alerts (optional)**

Copy `.env.example` to `.env` and fill in your Gmail credentials:
```
ALERT_EMAIL_FROM=your_gmail@gmail.com
ALERT_EMAIL_PASSWORD=your_app_password
```

> Gmail requires an App Password (not your account password). Generate one at: Google Account → Security → 2-Step Verification → App Passwords.

Update the recipient in `config.yaml`:
```yaml
alerts:
  email_to: "your@email.com"
```

If email is not configured, alerts are printed to the terminal instead.

---

## Running the Project

Open two terminals from the project folder:

**Terminal 1 — monitoring loop:**
```bash
python runner.py
```

**Terminal 2 — dashboard:**
```bash
streamlit run dashboard/app.py
```

Open `http://localhost:8501` in your browser.

---

## Dashboard

The dashboard has three sections:

- **Status cards** — one per pipeline showing 🟢 / 🟡 / 🔴 health status, row count, and last run time
- **Row count trend** — Plotly line chart showing the last 20 runs per pipeline (drops are immediately visible)
- **Alert log** — table of recent alerts with pipeline, check type, severity, and message

The sidebar has **Failure Injection** controls for demo and testing purposes.

---

## Failure Injection (Demo Tool)

Use the sidebar in the dashboard to simulate real-world failures:

| Mode | What It Simulates | Monitor That Catches It |
|---|---|---|
| **Null Spike** | 45% of a key column randomly set to null | Null Rate Monitor |
| **Row Drop** | Only 12% of rows survive (88% dropped) | Volume Monitor (IQR) |
| **Schema Change** | A required column removed | Schema Monitor |
| **Stale** | Pipeline stops running entirely | Freshness Monitor |

Set the mode, click **Apply**, and the failure appears in the dashboard within 20 seconds.

---

## Alert Design

Alerts include a **10-minute cooldown** per pipeline per check type. If a pipeline stays broken across multiple cycles, only one alert fires — not one per cycle. This prevents alert fatigue, following the same deduplication pattern used by PagerDuty and Grafana.

Example alert:
```
Subject: [CRITICAL] orders — null_rate failed

Pipeline:   orders
Check:      null_rate
Severity:   CRITICAL
Details:    'payment_value' is 45.0% null (limit: 2.0%)
Time:       2026-05-22 03:17 UTC

This alert will not repeat for 10 minutes.
```

---

## Configuration

All thresholds are defined in `config.yaml`. No code changes needed to tune monitoring rules.

```yaml
pipelines:
  orders:
    freshness_max_minutes: 3      # alert if pipeline hasn't run in 3 min
    min_rows: 100                 # minimum acceptable row count
    max_null_pct:
      customer_id: 0.0            # customer_id must never be null
      payment_value: 2.0          # payment_value allows up to 2% null
    required_columns:
      - order_id
      - customer_id
      - order_status
      - order_purchase_timestamp
      - payment_value
```

---

## Tech Stack

| Tool | Purpose |
|---|---|
| Python | Core language |
| pandas | Data loading and transformation |
| numpy | IQR anomaly detection |
| SQLite | Storing run history and alert log |
| Streamlit | Live dashboard |
| Plotly | Interactive trend charts |
| PyYAML | Config management |
| smtplib | Email alerting |
| python-dotenv | Credential management |

---

## Dataset

**Brazilian E-Commerce Public Dataset by Olist**
- Source: [Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
- ~100,000 real orders from 2016–2018
- 9 relational CSV files covering orders, payments, products, sellers, customers, and reviews
- Contains real data quality issues: missing delivery dates on cancelled orders, null review comments, inconsistent product dimensions
