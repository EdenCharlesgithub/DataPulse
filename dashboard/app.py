import sys
import os
import json
from datetime import datetime, timedelta, timezone

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import yaml
from streamlit_autorefresh import st_autorefresh

# Allow imports from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import database as db


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURE_STATE_FILE = os.path.join(ROOT, "failure_state.json")
CONFIG_FILE = os.path.join(ROOT, "config.yaml")

st.set_page_config(
    page_title="DataPulse · Pipeline Monitor",
    layout="wide",
    page_icon="⬡",
    initial_sidebar_state="expanded",
)

st_autorefresh(interval=5000, key="autorefresh")


# ── Global CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@300;400;500;600;700&family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

.stApp { background: #080c14; }

section[data-testid="stSidebar"] {
    background: #0c1220;
    border-right: 1px solid #1a2540;
}
section[data-testid="stSidebar"] * { color: #8ba4c8 !important; }

/* ── Header ── */
.dash-header {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 18px 0 10px 0;
    border-bottom: 1px solid #1a2540;
    margin-bottom: 28px;
}
.dash-logo { font-size: 28px; line-height: 1; }
.dash-title {
    font-family: 'JetBrains Mono', monospace;
    font-size: 22px;
    font-weight: 700;
    color: #e2eaff;
    letter-spacing: 0.05em;
}
.dash-subtitle {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    color: #2d4a70;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    margin-top: 3px;
}
.dash-timestamp {
    margin-left: auto;
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    color: #2d4a70;
    text-align: right;
    line-height: 1.7;
}
.live-dot {
    display: inline-block;
    width: 7px; height: 7px;
    background: #00d4aa;
    border-radius: 50%;
    box-shadow: 0 0 8px #00d4aa;
    animation: blink 2s ease-in-out infinite;
    margin-right: 5px;
    vertical-align: middle;
}
@keyframes blink {
    0%, 100% { opacity: 1; } 50% { opacity: 0.3; }
}

/* ── Section headers ── */
.section-header {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 30px 0 16px 0;
}
.section-line {
    flex: 1;
    height: 1px;
    background: linear-gradient(90deg, #1a2540 60%, transparent);
}
.section-label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    font-weight: 700;
    color: #2d4a70;
    text-transform: uppercase;
    letter-spacing: 0.18em;
    white-space: nowrap;
}

/* ── Pipeline cards ── */
.pipeline-card {
    background: #0d1526;
    border: 1px solid #1a2a4a;
    border-radius: 8px;
    padding: 22px 22px 18px 22px;
    position: relative;
    overflow: hidden;
}
.pipeline-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2px;
    border-radius: 8px 8px 0 0;
}
.card-ok::before    { background: linear-gradient(90deg, #00d4aa, #008f72); }
.card-warn::before  { background: linear-gradient(90deg, #f0a500, #b87c00); }
.card-crit::before  { background: linear-gradient(90deg, #ff4b4b, #bb2222); }
.card-ok   { border-color: #0e2e24; }
.card-warn { border-color: #2e2200; }
.card-crit { border-color: #2e0e0e; }

.card-name {
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    font-weight: 700;
    color: #3d6096;
    text-transform: uppercase;
    letter-spacing: 0.16em;
    margin-bottom: 12px;
}
.card-count {
    font-family: 'JetBrains Mono', monospace;
    font-size: 42px;
    font-weight: 700;
    color: #e2eaff;
    line-height: 1;
}
.card-count-label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    color: #2d4a70;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    margin-top: 4px;
    margin-bottom: 16px;
}
.card-footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 4px;
}
.status-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 4px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
}
.pill-ok   { background: #081e18; color: #00d4aa; border: 1px solid #00d4aa22; }
.pill-warn { background: #1e1400; color: #f0a500; border: 1px solid #f0a50022; }
.pill-crit { background: #1e0808; color: #ff4b4b; border: 1px solid #ff4b4b22; }
.status-dot {
    width: 6px; height: 6px;
    border-radius: 50%;
    display: inline-block;
}
.dot-ok   { background: #00d4aa; box-shadow: 0 0 5px #00d4aa; }
.dot-warn { background: #f0a500; box-shadow: 0 0 5px #f0a500; }
.dot-crit {
    background: #ff4b4b;
    box-shadow: 0 0 5px #ff4b4b;
    animation: pulse-crit 1.2s ease-in-out infinite;
}
@keyframes pulse-crit {
    0%, 100% { box-shadow: 0 0 5px #ff4b4b; opacity: 1; }
    50%       { box-shadow: 0 0 14px #ff4b4b; opacity: 0.6; }
}
.card-last-run {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    color: #2d4a70;
}

/* ── Healthy banner ── */
.healthy-banner {
    display: flex;
    align-items: center;
    gap: 12px;
    background: #081a14;
    border: 1px solid #00d4aa18;
    border-left: 3px solid #00d4aa;
    border-radius: 6px;
    padding: 14px 18px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 12px;
    color: #00d4aa;
    letter-spacing: 0.04em;
}

/* ── Streamlit overrides ── */
hr {
    border: none !important;
    border-top: 1px solid #1a2540 !important;
    margin: 18px 0 !important;
}
[data-testid="stMetricValue"] {
    font-family: 'JetBrains Mono', monospace !important;
    color: #e2eaff !important;
}
.stPlotlyChart {
    border: 1px solid #1a2540;
    border-radius: 8px;
    overflow: hidden;
}
[data-testid="stDataFrame"] {
    border: 1px solid #1a2540 !important;
    border-radius: 6px !important;
}
div[data-testid="stToggle"] label {
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important;
    color: #3d6096 !important;
}
</style>
""", unsafe_allow_html=True)


# ── Helpers ───────────────────────────────────────────────────────────────────

def load_config():
    with open(CONFIG_FILE) as f:
        return yaml.safe_load(f)


def get_failure_modes():
    if os.path.exists(FAILURE_STATE_FILE):
        with open(FAILURE_STATE_FILE) as f:
            return json.load(f)
    return {}


def set_failure_mode(pipeline_name, mode):
    modes = get_failure_modes()
    modes[pipeline_name] = mode
    with open(FAILURE_STATE_FILE, "w") as f:
        json.dump(modes, f)


@st.cache_data(ttl=5)
def fetch_status():
    return db.get_pipeline_status()


def fetch_alerts():
    return db.get_recent_alerts(limit=50)


@st.cache_data(ttl=5)
def fetch_history(pipeline_name):
    return db.get_run_history(pipeline_name, n=20)


def pipeline_health(pipeline_name, alerts_list):
    now = _now()
    window_2m  = now - timedelta(minutes=2)
    window_45s = now - timedelta(seconds=45)

    relevant = [
        a for a in alerts_list
        if a["pipeline_name"] == pipeline_name
        and datetime.fromisoformat(a["fired_at"]) >= window_2m
    ]
    if not relevant:
        return "ok", "NOMINAL"

    very_recent = [
        a for a in relevant
        if datetime.fromisoformat(a["fired_at"]) >= window_45s
    ]
    return ("crit", "CRITICAL") if very_recent else ("warn", "WARNING")


def time_ago(ts_str):
    if not ts_str:
        return "never"
    delta = (_now() - datetime.fromisoformat(ts_str)).total_seconds()
    if delta < 60:
        return f"{int(delta)}s ago"
    return f"{int(delta // 60)}m {int(delta % 60)}s ago"


# ── Data ──────────────────────────────────────────────────────────────────────
config      = load_config()
statuses    = fetch_status()
alerts_list = fetch_alerts()
PIPELINES   = ["orders", "products", "reviews"]

# ── Toasts ────────────────────────────────────────────────────────────────────
if "seen_alerts" not in st.session_state:
    st.session_state["seen_alerts"] = set()

now_for_toast   = _now()
two_minutes_ago = now_for_toast - timedelta(minutes=2)

for a in alerts_list:
    alert_key = f"{a['fired_at']}_{a['pipeline_name']}_{a['check_type']}"
    fired_dt  = datetime.fromisoformat(a["fired_at"])
    if fired_dt >= two_minutes_ago and alert_key not in st.session_state["seen_alerts"]:
        sev  = a.get("severity", "").lower()
        icon = "🚨" if sev == "critical" else "⚠️"
        st.toast(f"{a['pipeline_name'].upper()} — {a['message']}", icon=icon)
    st.session_state["seen_alerts"].add(alert_key)


# ── Header ────────────────────────────────────────────────────────────────────
ts = _now().strftime("%Y-%m-%d  %H:%M:%S")
st.markdown(f"""
<div class="dash-header">
  <div class="dash-logo">⬡</div>
  <div>
    <div class="dash-title">DATAPULSE</div>
    <div class="dash-subtitle">Pipeline Observability &nbsp;·&nbsp; Olist E-Commerce</div>
  </div>
  <div class="dash-timestamp">
    <div><span class="live-dot"></span><span style="color:#00d4aa;font-weight:600;">LIVE</span></div>
    <div>{ts} UTC</div>
    <div style="font-size:10px;color:#1e3050;">↻ auto-refresh every 5s</div>
  </div>
</div>
""", unsafe_allow_html=True)


# ── Pipeline Status Cards ─────────────────────────────────────────────────────
st.markdown("""
<div class="section-header">
  <span class="section-label">▤ &nbsp;Pipeline Status</span>
  <div class="section-line"></div>
</div>
""", unsafe_allow_html=True)

cols = st.columns(3)
for col, name in zip(cols, PIPELINES):
    info      = statuses.get(name, {})
    status, label = pipeline_health(name, alerts_list)
    row_count = info.get("row_count", "—")
    last_run  = time_ago(info.get("run_timestamp"))
    row_disp  = f"{row_count:,}" if isinstance(row_count, int) else str(row_count)

    with col:
        st.markdown(f"""
<div class="pipeline-card card-{status}">
  <div class="card-name">{name}</div>
  <div class="card-count">{row_disp}</div>
  <div class="card-count-label">rows ingested</div>
  <div class="card-footer">
    <span class="status-pill pill-{status}">
      <span class="status-dot dot-{status}"></span>{label}
    </span>
    <span class="card-last-run">{last_run}</span>
  </div>
</div>
""", unsafe_allow_html=True)


# ── Row Count Trend ───────────────────────────────────────────────────────────
st.markdown("""
<div class="section-header">
  <span class="section-label">▲ &nbsp;Row Count Trend &nbsp;·&nbsp; Last 20 Runs</span>
  <div class="section-line"></div>
</div>
""", unsafe_allow_html=True)

PALETTE = {
    "orders":   {"line": "#00d4ff", "fill": "rgba(0,212,255,0.05)"},
    "products": {"line": "#a855f7", "fill": "rgba(168,85,247,0.05)"},
    "reviews":  {"line": "#00d4aa", "fill": "rgba(0,212,170,0.05)"},
}

fig = go.Figure()
for name in PIPELINES:
    history = fetch_history(name)
    if not history:
        continue
    df_h = pd.DataFrame(history).sort_values("run_timestamp")
    c = PALETTE[name]
    fig.add_trace(go.Scatter(
        x=df_h["run_timestamp"],
        y=df_h["row_count"],
        name=name.upper(),
        mode="lines+markers",
        line=dict(color=c["line"], width=2),
        marker=dict(size=5, color=c["line"], line=dict(color="#080c14", width=1.5)),
        fill="tozeroy",
        fillcolor=c["fill"],
        hovertemplate=f"<b>{name.upper()}</b><br>%{{x}}<br>Rows: <b>%{{y:,}}</b><extra></extra>",
    ))

fig.update_layout(
    height=300,
    margin=dict(t=16, b=8, l=0, r=0),
    paper_bgcolor="#0d1526",
    plot_bgcolor="#0d1526",
    font=dict(family="JetBrains Mono", color="#3d6096", size=11),
    xaxis=dict(
        title=None, gridcolor="#111e30", linecolor="#1a2540",
        tickfont=dict(color="#2d4a70", size=10), showgrid=True,
    ),
    yaxis=dict(
        title=None, gridcolor="#111e30", linecolor="#1a2540",
        tickfont=dict(color="#2d4a70", size=10), showgrid=True,
    ),
    legend=dict(
        orientation="h", y=1.08, x=0,
        bgcolor="rgba(0,0,0,0)", font=dict(size=11, color="#5a7faa"),
    ),
    hovermode="x unified",
    hoverlabel=dict(
        bgcolor="#0d1526", bordercolor="#1a2540",
        font=dict(family="JetBrains Mono", size=11),
    ),
)
st.plotly_chart(fig, use_container_width=True)


# ── Alert Log ─────────────────────────────────────────────────────────────────
left, right = st.columns([4, 1])
with left:
    st.markdown("""
<div class="section-header" style="margin-bottom:0">
  <span class="section-label">⚑ &nbsp;Alert Log</span>
  <div class="section-line"></div>
</div>
""", unsafe_allow_html=True)
with right:
    show_all = st.toggle("Show full history", value=False)

if alerts_list:
    df_alerts = pd.DataFrame(alerts_list)[
        ["fired_at", "pipeline_name", "check_type", "severity", "message"]
    ]
    df_alerts.columns = ["Time (UTC)", "Pipeline", "Check", "Severity", "Message"]
    df_alerts["Pipeline"] = df_alerts["Pipeline"].str.upper()
    df_alerts["Check"]    = df_alerts["Check"].str.upper()
    df_alerts["Severity"] = df_alerts["Severity"].str.upper()

    if not show_all:
        cutoff    = (_now() - timedelta(minutes=2)).isoformat()
        df_alerts = df_alerts[df_alerts["Time (UTC)"] >= cutoff]

    def row_color(row):
        if row["Severity"] == "CRITICAL":
            return [
                "background-color:#120606;color:#884444",
                "background-color:#120606;color:#e2eaff;font-family:JetBrains Mono,monospace",
                "background-color:#120606;color:#3d6096;font-family:JetBrains Mono,monospace",
                "background-color:#120606;color:#ff4b4b;font-weight:700;font-family:JetBrains Mono,monospace",
                "background-color:#120606;color:#884444",
            ]
        return [
            "background-color:#120e00;color:#887744",
            "background-color:#120e00;color:#e2eaff;font-family:JetBrains Mono,monospace",
            "background-color:#120e00;color:#3d6096;font-family:JetBrains Mono,monospace",
            "background-color:#120e00;color:#f0a500;font-weight:700;font-family:JetBrains Mono,monospace",
            "background-color:#120e00;color:#887744",
        ]

    if df_alerts.empty:
        st.markdown("""
<div class="healthy-banner">
  <span style="font-size:16px;font-weight:700;">✓</span>
  All pipelines nominal &nbsp;—&nbsp; no alerts in the last 2 minutes
</div>
""", unsafe_allow_html=True)
    else:
        st.dataframe(
            df_alerts.style.apply(row_color, axis=1),
            use_container_width=True,
            hide_index=True,
        )
else:
    st.markdown("""
<div class="healthy-banner">
  <span style="font-size:16px;font-weight:700;">✓</span>
  All pipelines nominal &nbsp;—&nbsp; alert log is clear
</div>
""", unsafe_allow_html=True)


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
<div style="padding:16px 0 12px 0;border-bottom:1px solid #1a2540;margin-bottom:14px;">
  <div style="font-family:'JetBrains Mono',monospace;font-size:14px;font-weight:700;color:#5a7faa;letter-spacing:0.06em;">⬡ DATAPULSE</div>
  <div style="font-family:'JetBrains Mono',monospace;font-size:9px;color:#2d4a70;text-transform:uppercase;letter-spacing:0.16em;margin-top:4px;">Failure Injection Console</div>
</div>
<div style="font-family:'JetBrains Mono',monospace;font-size:10px;color:#2d4a70;line-height:1.7;margin-bottom:14px;">
  Simulate real-world data quality<br>failures for demo &amp; testing.<br>
  Changes apply on the next run.
</div>
""", unsafe_allow_html=True)

    current_modes = get_failure_modes()
    MODES = ["normal", "null_spike", "row_drop", "schema_change", "stale"]
    MODE_LABELS = {
        "normal":        "Normal  ·  no injection",
        "null_spike":    "Null Spike  ·  45% key col null",
        "row_drop":      "Row Drop  ·  12% rows survive",
        "schema_change": "Schema Change  ·  col removed",
        "stale":         "Stale  ·  pipeline skips run",
    }

    for name in PIPELINES:
        current = current_modes.get(name, "normal")
        st.markdown(f"""
<div style="font-family:'JetBrains Mono',monospace;font-size:11px;font-weight:700;
color:#4a7aaa;text-transform:uppercase;letter-spacing:0.12em;
margin-top:16px;margin-bottom:5px;padding-top:12px;border-top:1px solid #1a2540;">
{name}
</div>
""", unsafe_allow_html=True)
        selected = st.selectbox(
            "Mode",
            MODES,
            index=MODES.index(current),
            format_func=lambda m, labels=MODE_LABELS: labels[m],
            key=f"sel_{name}",
            label_visibility="collapsed",
        )
        if st.button(f"Apply  →  {name}", key=f"btn_{name}", use_container_width=True):
            set_failure_mode(name, selected)
            st.success(f"✓  {name}  →  {selected}")

    st.markdown("""
<div style="margin-top:28px;padding-top:14px;border-top:1px solid #1a2540;
font-family:'JetBrains Mono',monospace;font-size:9px;color:#1e3050;
text-transform:uppercase;letter-spacing:0.14em;line-height:2;">
  Olist E-Commerce Dataset<br>
  ~100K orders · 2016–2018<br>
  SQLite · Streamlit · Plotly
</div>
""", unsafe_allow_html=True)
