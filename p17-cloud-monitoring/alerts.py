"""
alerts.py - Alert engine (owner: Mariam Adous)

Reads the metrics and raises an ALERT when a metric stays beyond its
threshold for a minimum number of consecutive minutes (the "duration").
Example: CPU above 90% for 5 minutes -> "High CPU utilization".

An alert only says that something is abnormal. It is NOT the root cause.
The likely cause and investigation steps are added later by incidents.py.
"""

import copy
import math

# limit    = the threshold value
# duration = consecutive minutes beyond the limit before an alert is raised
DEFAULT_THRESHOLDS = {
    "cpu": {"limit": 90, "duration": 5},          # percent
    "memory": {"limit": 90, "duration": 5},       # percent
    "latency_ms": {"limit": 500, "duration": 3},  # milliseconds
    "up": {"limit": 0, "duration": 2},            # server is down when up == 0
}

ALERT_NAMES = {
    "cpu": "High CPU utilization",
    "memory": "Memory exhaustion",
    "latency_ms": "High latency",
    "up": "Server down",
}


def default_thresholds():
    """Return a fresh copy so callers can change it safely."""
    return copy.deepcopy(DEFAULT_THRESHOLDS)


def validate_thresholds(thresholds):
    """Reject invalid input (e.g. negative thresholds). Raises ValueError."""
    for metric, rule in thresholds.items():
        if metric not in DEFAULT_THRESHOLDS:
            raise ValueError(f"Unknown metric: {metric}")
        limit, duration = rule.get("limit"), rule.get("duration")
        if not isinstance(limit, (int, float)) or not isinstance(duration, (int, float)) \
                or not math.isfinite(limit) or not math.isfinite(duration):
            raise ValueError(f"{metric}: limit and duration must be numbers")
        if duration < 1 or int(duration) != duration:
            raise ValueError(f"{metric}: duration must be a whole number of minutes (1 or more)")
        if metric == "up":
            continue  # 'up' is a yes/no metric, its limit is fixed at 0
        if limit < 0:
            raise ValueError(f"{metric}: threshold cannot be negative")
        if limit == 0:
            raise ValueError(f"{metric}: threshold must be greater than 0")
        if metric in ("cpu", "memory") and not 0 < limit <= 100:
            raise ValueError(f"{metric}: threshold must be between 0 and 100 percent")
    return True


def _is_breach(metric, value, limit):
    if metric == "up":
        return value == 0
    if value is None or value != value:  # no reading (NaN), e.g. while the server is down
        return False
    return value > limit


def rules_for(server, thresholds, server_limits=None):
    """
    Rules for one server: the common thresholds, with its own limits on top.
    Example: server_limits = {"db-01": {"memory": 95}} because a database
    server normally uses more memory than a web server.
    """
    rules = copy.deepcopy(thresholds)
    for metric, limit in (server_limits or {}).get(server, {}).items():
        rules[metric]["limit"] = limit
    validate_thresholds(rules)
    return rules


def detect_alerts(df, thresholds=None, server_limits=None):
    """
    Scan the metrics and return a list of alerts (one per problem episode).
    server_limits (optional) gives some servers their own limits.

    Each alert is a dict with: server, metric, alert, start_minute,
    detected_minute, end_minute, started_at, detected_at, ended_at,
    peak_value, limit, duration. end_minute/ended_at is the last minute
    the problem was still happening.
    """
    thresholds = thresholds or default_thresholds()
    validate_thresholds(thresholds)
    alerts = []

    for server, rows in df.sort_values("minute").groupby("server"):
        rows = rows.reset_index(drop=True)
        for metric, rule in rules_for(server, thresholds, server_limits).items():
            limit, duration = rule["limit"], int(rule["duration"])
            streak_start, streak, raised, peak = None, 0, False, None
            for i, row in rows.iterrows():
                value = row[metric]
                if _is_breach(metric, value, limit):
                    if streak == 0:
                        streak_start, peak, raised = i, value, False
                    streak += 1
                    peak = min(peak, value) if metric == "up" else max(peak, value)
                    if streak == duration and not raised:
                        start_row = rows.loc[streak_start]
                        alerts.append({
                            "server": server,
                            "metric": metric,
                            "alert": ALERT_NAMES[metric],
                            "start_minute": int(start_row["minute"]),
                            "detected_minute": int(row["minute"]),
                            "started_at": start_row["time"],
                            "detected_at": row["time"],
                            "end_minute": int(row["minute"]),
                            "ended_at": row["time"],
                            "peak_value": float(value) if metric != "up" else 0.0,
                            "limit": limit,
                            "duration": duration,
                        })
                        raised = True
                    elif raised:
                        alerts[-1]["end_minute"] = int(row["minute"])
                        alerts[-1]["ended_at"] = row["time"]
                        if metric != "up":
                            alerts[-1]["peak_value"] = float(max(alerts[-1]["peak_value"], value))
                else:
                    streak, raised = 0, False
    return sorted(alerts, key=lambda a: a["detected_minute"])
