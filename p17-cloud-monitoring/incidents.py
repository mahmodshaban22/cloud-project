"""
incidents.py - Incident history (owner: Mahmod Shaban, team leader)

Turns each alert into an INCIDENT record and saves it in a SQLite
database, so the history survives a restart.

Every incident keeps three things SEPARATE:
  1. the alert        -> what we observed (symptom)
  2. the likely cause -> possible explanations, NOT confirmed
  3. investigation steps -> what the administrator should check
                            to find the real root cause
"""

import sqlite3

import pandas as pd

DB_PATH = "monitoring.db"

# Possible causes and checks for each type of alert.
PLAYBOOK = {
    "cpu": {
        "likely_cause": "A stuck or runaway process, a sudden traffic increase, "
                        "or too little CPU capacity for the workload.",
        "steps": [
            "List the processes using the most CPU.",
            "Compare current traffic with the normal level for this time.",
            "Check recent deployments or scheduled jobs.",
            "If load is genuine, consider scaling out (auto-scaling).",
        ],
    },
    "memory": {
        "likely_cause": "A memory leak in the application, too many open "
                        "connections, or a cache growing without limit.",
        "steps": [
            "Check which process memory keeps growing over time.",
            "Look for a recent release that may contain a leak.",
            "Check the number of open connections and cache size.",
            "Restart only as a temporary fix; record it and keep investigating.",
        ],
    },
    "latency_ms": {
        "likely_cause": "Slow database queries, network congestion, or an "
                        "overloaded dependency (another service).",
        "steps": [
            "Check whether CPU or memory on the same server is also high.",
            "Check the response time of the database and other dependencies.",
            "Look at network traffic and errors.",
            "Compare with other servers to see if the problem is local or global.",
        ],
    },
    "up": {
        "likely_cause": "The server or its service crashed, a network failure, "
                        "or a failed health check.",
        "steps": [
            "Check whether the server answers ping and the service is running.",
            "Read the last system and application logs before the failure.",
            "Fail over to a backup server if one exists (disaster recovery).",
            "Record the downtime duration for the SLA report.",
        ],
    },
}


def init_db(path=DB_PATH):
    with sqlite3.connect(path) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                server TEXT NOT NULL,
                metric TEXT NOT NULL,
                alert TEXT NOT NULL,
                peak_value REAL,
                threshold TEXT,
                started_at TEXT NOT NULL,
                detected_at TEXT NOT NULL,
                ended_at TEXT,
                status TEXT NOT NULL DEFAULT 'Open',
                likely_cause TEXT,
                investigation_steps TEXT,
                UNIQUE(server, metric, started_at)
            )""")
        # Older databases were created without ended_at: add it if missing.
        cols = [r[1] for r in con.execute("PRAGMA table_info(incidents)")]
        if "ended_at" not in cols:
            con.execute("ALTER TABLE incidents ADD COLUMN ended_at TEXT")


def save_incidents(alerts, path=DB_PATH):
    """
    Save alerts as incidents and return how many NEW incidents were added.
    If the same problem is already saved (same server and metric, overlapping
    time), it is updated instead of duplicated, and its status is kept. This
    happens when the user changes a threshold and the start time moves.
    """
    init_db(path)
    new = 0
    with sqlite3.connect(path) as con:
        for a in alerts:
            started, detected = str(a["started_at"]), str(a["detected_at"])
            ended = str(a.get("ended_at", a["detected_at"]))
            threshold = f"{a['limit']} for {a['duration']} min"
            old = con.execute(
                """SELECT id FROM incidents WHERE server = ? AND metric = ?
                   AND started_at <= ? AND COALESCE(ended_at, detected_at) >= ?
                   ORDER BY started_at""",
                (a["server"], a["metric"], ended, started)).fetchone()
            if old:
                con.execute(
                    """UPDATE OR REPLACE incidents SET peak_value = ?, threshold = ?,
                       started_at = ?, detected_at = ?, ended_at = ? WHERE id = ?""",
                    (a["peak_value"], threshold, started, detected, ended, old[0]))
            else:
                info = PLAYBOOK[a["metric"]]
                con.execute(
                    """INSERT INTO incidents
                       (server, metric, alert, peak_value, threshold, started_at,
                        detected_at, ended_at, likely_cause, investigation_steps)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (a["server"], a["metric"], a["alert"], a["peak_value"], threshold,
                     started, detected, ended, info["likely_cause"], "\n".join(info["steps"])))
                new += 1
    return new


def load_incidents(path=DB_PATH):
    init_db(path)
    with sqlite3.connect(path) as con:
        return pd.read_sql_query("SELECT * FROM incidents ORDER BY detected_at", con)


def update_status(incident_id, status, path=DB_PATH):
    if status not in ("Open", "Investigating", "Resolved"):
        raise ValueError("status must be Open, Investigating or Resolved")
    with sqlite3.connect(path) as con:
        con.execute("UPDATE incidents SET status = ? WHERE id = ?", (status, incident_id))


def clear_incidents(path=DB_PATH):
    init_db(path)
    with sqlite3.connect(path) as con:
        con.execute("DELETE FROM incidents")
