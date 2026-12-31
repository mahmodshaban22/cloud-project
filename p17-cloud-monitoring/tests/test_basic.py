"""
Test cases. Run with:  python -m pytest -v
Each test states the expected result; pytest reports the actual result.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alerts import default_thresholds, detect_alerts, validate_thresholds  # noqa: E402
from generator import generate_metrics  # noqa: E402
from incidents import load_incidents, save_incidents, update_status  # noqa: E402
from report import build_report, uptime_summary  # noqa: E402


def one_problem(kind, server="web-01", start=20, duration=8):
    return [{"server": server, "type": kind, "start": start, "duration": duration}]


# TC1 - Expected: a CPU spike of 8 minutes raises exactly one "High CPU" alert.
def test_tc1_cpu_spike_detected():
    df = generate_metrics(60, one_problem("cpu_spike"), seed=1)
    alerts = [a for a in detect_alerts(df) if a["metric"] == "cpu"]
    assert len(alerts) == 1
    assert alerts[0]["server"] == "web-01"
    assert alerts[0]["detected_minute"] == 24  # start 20 + 5 minutes - 1


# TC2 - Expected: normal data with short noise spikes raises no alert.
def test_tc2_no_false_alerts_on_normal_data():
    df = generate_metrics(120, scenarios=[], seed=7, noise_spikes=True)
    assert detect_alerts(df) == []


# TC3 - Expected: high latency and downtime are both detected.
def test_tc3_latency_and_downtime_detected():
    scenarios = one_problem("high_latency", "app-01", 10, 6) + one_problem("downtime", "db-01", 30, 4)
    names = {a["alert"] for a in detect_alerts(generate_metrics(60, scenarios, seed=3))}
    assert {"High latency", "Server down"} <= names


# TC4 - Expected: a negative threshold is rejected with an error (invalid input).
def test_tc4_negative_threshold_rejected():
    th = default_thresholds()
    th["cpu"]["limit"] = -50
    with pytest.raises(ValueError):
        validate_thresholds(th)


# TC5 - Expected: raising the CPU threshold above the spike removes the alert.
def test_tc5_threshold_change_changes_result():
    df = generate_metrics(60, one_problem("cpu_spike"), seed=1, noise_spikes=False)
    th = default_thresholds()
    assert any(a["metric"] == "cpu" for a in detect_alerts(df, th))
    th["cpu"]["limit"] = 99.5
    assert not any(a["metric"] == "cpu" for a in detect_alerts(df, th))


# TC6 - Expected: incidents are saved, survive reloading, are not duplicated,
# and keep the alert separate from the likely cause and investigation steps.
def test_tc6_incident_history_saved(tmp_path):
    db = str(tmp_path / "test.db")
    alerts = detect_alerts(generate_metrics(60, one_problem("memory_leak", "db-01", 10, 15), seed=5))
    assert save_incidents(alerts, db) == len(alerts) >= 1
    assert save_incidents(alerts, db) == 0  # second save adds nothing
    inc = load_incidents(db)
    row = inc.iloc[0]
    assert row["alert"] == "Memory exhaustion"
    assert row["likely_cause"] and row["investigation_steps"]
    assert row["alert"] not in row["likely_cause"]


# TC7 - Expected: a threshold of 0 or a non-number (NaN) is rejected.
def test_tc7_zero_and_nan_thresholds_rejected():
    for metric, value in [("latency_ms", 0), ("cpu", float("nan"))]:
        th = default_thresholds()
        th[metric]["limit"] = value
        with pytest.raises(ValueError):
            validate_thresholds(th)


# TC8 - Expected: the alert records when the problem ended, and a short
# simulation (5 minutes) runs without crashing.
def test_tc8_alert_end_time_and_short_run():
    alerts = [a for a in detect_alerts(generate_metrics(60, one_problem("cpu_spike"), seed=1, noise_spikes=False))
              if a["metric"] == "cpu"]
    assert alerts[0]["start_minute"] == 20 and alerts[0]["end_minute"] == 27  # 8 minutes: 20..27
    assert len(generate_metrics(5)) == 15


# ---------------- Final version: failure cases and new features ----------------

def cpu_values(values, server="web-01"):
    """Normal data where the CPU of one server is replaced from minute 20."""
    df = generate_metrics(60, scenarios=[], seed=1, noise_spikes=False)
    rows = df.index[df["server"] == server][20:20 + len(values)]
    df.loc[rows, "cpu"] = values
    return df


# TC9 - Expected (failure case): a 4-minute problem is missed by the 5-minute rule.
def test_tc9_short_problem_is_missed():
    assert detect_alerts(cpu_values([95.0] * 4)) == []
    assert len(detect_alerts(cpu_values([95.0] * 5))) == 1


# TC10 - Expected (failure case): exactly at the limit is not a breach.
def test_tc10_value_just_under_limit_is_missed():
    assert detect_alerts(cpu_values([90.0] * 30)) == []
    assert len(detect_alerts(cpu_values([90.1] * 30))) == 1


# TC11 - Expected (failure case): one normal minute resets the counter.
def test_tc11_one_minute_dip_resets_counter():
    assert detect_alerts(cpu_values([95.0] * 4 + [50.0] + [95.0] * 4)) == []


# TC12 - Expected: a separate limit changes the result of that server only.
def test_tc12_separate_server_limit():
    df = generate_metrics()
    same = {a["alert"]: a["detected_minute"] for a in detect_alerts(df)}
    own = {a["alert"]: a["detected_minute"] for a in detect_alerts(df, server_limits={"db-01": {"memory": 95}})}
    assert same["Memory exhaustion"] == 49 and own["Memory exhaustion"] == 56
    assert same["High CPU utilization"] == own["High CPU utilization"]
    with pytest.raises(ValueError):
        detect_alerts(df, server_limits={"db-01": {"memory": -5}})


# TC13 - Expected: changing a threshold updates the saved incident, keeps its
# status and does not create a second record of the same problem.
def test_tc13_threshold_change_updates_incident(tmp_path):
    db, df = str(tmp_path / "test.db"), generate_metrics()
    assert save_incidents(detect_alerts(df), db) == 4
    memory_id = int(load_incidents(db).query("metric == 'memory'")["id"].iloc[0])
    update_status(memory_id, "Resolved", db)
    assert save_incidents(detect_alerts(df, server_limits={"db-01": {"memory": 95}}), db) == 0
    inc = load_incidents(db)
    assert len(inc) == 4
    row = inc[inc["id"] == memory_id].iloc[0]
    assert row["status"] == "Resolved" and "95" in row["threshold"]


# TC14 - Expected: 4 minutes down out of 120 = 96.67% uptime, target not met,
# and the report contains every incident with the three separate parts.
def test_tc14_uptime_and_report(tmp_path):
    db, df = str(tmp_path / "test.db"), generate_metrics()
    up = uptime_summary(df).set_index("server")
     #TC15 - Expected: raising the latency limit to 800 removes the latency alert.
def test_tc15_latency_limit_change():
 df = generate_metrics()
 th = default_thresholds()
 assert any(a["metric"] == "latency_ms" for a in detect_alerts(df, th))
 th["latency_ms"]["limit"] = 800
 assert not any(a["metric"] == "latency_ms" for a in detect_alerts(df, th))
    assert up.loc["web-01", "minutes_down"] == 4 and up.loc["web-01", "uptime_%"] == 96.67
    assert up.loc["web-01", "target_met"] == "No" and up.loc["db-01", "target_met"] == "Yes"
    save_incidents(detect_alerts(df), db)
    html = build_report(load_incidents(db), uptime_summary(df))
    assert html.count("Likely cause (not confirmed)") == 4 == html.count("Investigation steps")
