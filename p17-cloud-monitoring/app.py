"""
app.py - Monitoring dashboard (owner: Mahmod Shaban, team leader)

Run with:  streamlit run app.py
Then open the address it prints (usually http://localhost:8501).
"""

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from alerts import default_thresholds, detect_alerts, rules_for, validate_thresholds
from generator import SERVERS, generate_metrics
from incidents import clear_incidents, load_incidents, save_incidents, update_status
from report import build_report, uptime_summary

st.set_page_config(page_title="P17 Cloud Monitoring", layout="wide")
st.title("Cloud Monitoring and Incident Dashboard")
st.caption("Synthetic data for fictional servers (simulation mode).")

LABELS = {"cpu": "CPU (%)", "memory": "Memory (%)", "latency_ms": "Latency (ms)", "up": "Uptime (1 = up)"}

# ---------------- Sidebar: data and thresholds ----------------
with st.sidebar:
    st.header("Simulation")
    minutes = st.number_input("Minutes to simulate", 30, 600, 120, step=10)
    seed = st.number_input("Random seed", 0, 9999, 42)

    st.header("Alert thresholds")
    # Default values come from alerts.py, so changing a default there
    # automatically changes the starting value shown here.
    th = default_thresholds()
    th["cpu"]["limit"] = st.number_input("CPU limit (%)", value=float(th["cpu"]["limit"]), step=1.0)
    th["cpu"]["duration"] = st.number_input("CPU duration (min)", value=int(th["cpu"]["duration"]), step=1)
    th["memory"]["limit"] = st.number_input("Memory limit (%)", value=float(th["memory"]["limit"]), step=1.0)
    th["memory"]["duration"] = st.number_input("Memory duration (min)", value=int(th["memory"]["duration"]), step=1)
    th["latency_ms"]["limit"] = st.number_input("Latency limit (ms)", value=float(th["latency_ms"]["limit"]), step=10.0)
    th["latency_ms"]["duration"] = st.number_input("Latency duration (min)", value=int(th["latency_ms"]["duration"]), step=1)
    th["up"]["duration"] = st.number_input("Downtime duration (min)", value=int(th["up"]["duration"]), step=1)

    server_limits = {}
    if st.checkbox("Separate memory limit for db-01",
                   help="A database server normally uses more memory than a web server."):
        server_limits["db-01"] = {"memory": st.number_input("db-01 memory limit (%)", value=95.0, step=1.0)}

    st.header("Service level")
    sla = st.number_input("Uptime target (%)", 0.0, 100.0, 99.9, step=0.1)

    if st.button("Clear incident history"):
        clear_incidents()
        st.session_state["just_cleared"] = True  # keep the history empty until something changes
        st.success("Incident history cleared.")

# Invalid input is rejected with a clear message instead of crashing.
try:
    validate_thresholds(th)
    for name in server_limits:
        rules_for(name, th, server_limits)
except ValueError as err:
    st.error(f"Invalid threshold: {err}")
    st.stop()


@st.cache_data
def get_data(minutes, seed):
    return generate_metrics(minutes=int(minutes), seed=int(seed))


@st.cache_data
def get_alerts(minutes, seed, th_key):
    # Cached: the alerts are only recalculated when the data or thresholds change.
    return detect_alerts(get_data(minutes, seed), *json.loads(th_key))


df = get_data(minutes, seed)
th_key = json.dumps([th, server_limits], sort_keys=True)
alerts = get_alerts(minutes, seed, th_key)
if st.session_state.pop("just_cleared", False):
    st.session_state["saved_key"] = (minutes, seed, th_key)
    st.session_state["new_count"] = 0
elif st.session_state.get("saved_key") != (minutes, seed, th_key):
    new = save_incidents(alerts)  # write to the database only when something changed
    st.session_state["saved_key"] = (minutes, seed, th_key)
    st.session_state["new_count"] = new
new = st.session_state.get("new_count", 0)

c1, c2, c3 = st.columns(3)
c1.metric("Servers monitored", df["server"].nunique())
c2.metric("Alerts in this run", len(alerts))
c3.metric("New incidents saved", new)

# ---------------- Charts ----------------
server = st.selectbox("Server", SERVERS)
sdf = df[df["server"] == server]
rules = rules_for(server, th, server_limits)
cols = st.columns(2)
for i, metric in enumerate(["cpu", "memory", "latency_ms", "up"]):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=sdf["time"], y=sdf[metric], mode="lines", name=LABELS[metric]))
    if metric != "up":
        fig.add_hline(y=rules[metric]["limit"], line_dash="dash", line_color="red",
                      annotation_text="threshold")
    for a in alerts:
        if a["server"] == server and a["metric"] == metric:
            # Shade the whole problem: from its start until it ended.
            fig.add_vrect(x0=a["started_at"], x1=a["ended_at"] + pd.Timedelta(minutes=1),
                          fillcolor="red", opacity=0.15, line_width=0)
    fig.update_layout(title=LABELS[metric], height=280, margin=dict(l=10, r=10, t=40, b=10),
                      showlegend=False)
    cols[i % 2].plotly_chart(fig, width="stretch")

# ---------------- Service level (SLA) ----------------
st.subheader("Service level")
uptime = uptime_summary(df, sla)
st.dataframe(uptime, width="stretch", hide_index=True)

# ---------------- Alert log ----------------
st.subheader("Alert log")
if alerts:
    log = pd.DataFrame(alerts)[["detected_at", "server", "alert", "peak_value",
                                "limit", "duration", "started_at", "ended_at"]]
    st.dataframe(log, width="stretch", hide_index=True)
else:
    st.info("No alerts with the current thresholds.")

# ---------------- Incident history ----------------
st.subheader("Incident history")
inc = load_incidents()
if inc.empty:
    st.info("No incidents recorded yet.")
else:
    st.dataframe(inc[["id", "detected_at", "server", "alert", "peak_value", "status"]],
                 width="stretch", hide_index=True)
    for _, row in inc.iterrows():
        with st.expander(f"#{row['id']} - {row['server']} - {row['alert']} ({row['status']})"):
            a, b, c = st.columns(3)
            a.markdown("**1. Alert (what we observed)**")
            ended = row["ended_at"] if row.get("ended_at") else row["detected_at"]
            a.write(f"{row['alert']}: peak {row['peak_value']} "
                    f"(threshold {row['threshold']}), started {row['started_at']}, "
                    f"detected {row['detected_at']}, last seen {ended}.")
            b.markdown("**2. Likely cause (not confirmed)**")
            b.write(row["likely_cause"])
            c.markdown("**3. Investigation steps**")
            for step in row["investigation_steps"].split("\n"):
                c.write(f"- {step}")
            status = st.selectbox("Status", ["Open", "Investigating", "Resolved"],
                                  index=["Open", "Investigating", "Resolved"].index(row["status"]),
                                  key=f"status_{row['id']}")
            if status != row["status"]:
                update_status(int(row["id"]), status)
                st.rerun()

    # ---------------- Incident report ----------------
    st.download_button("Download incident report", build_report(load_incidents(), uptime),
                       file_name="incident_report.html", mime="text/html")
