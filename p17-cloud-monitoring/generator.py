"""
generator.py - Synthetic cloud metrics generator (owner: Raneem Alquran)

Creates fake (synthetic) monitoring data for a few fictional servers,
one reading per minute. Normal readings contain small random noise and
a few short "noise spikes" that should NOT raise alerts. On top of that,
we inject real problems on purpose (scenarios) so we can check that the
alert engine detects them.

No real servers, credentials or personal data are used.
"""

from datetime import datetime, timedelta
import random

import pandas as pd

SERVERS = ["web-01", "app-01", "db-01"]
METRICS = ["cpu", "memory", "latency_ms", "up"]

# Problems injected on purpose (the "ground truth" for testing).
# start = minute the problem begins, duration = how many minutes it lasts.
DEFAULT_SCENARIOS = [
    {"server": "web-01", "type": "cpu_spike", "start": 20, "duration": 8},
    {"server": "db-01", "type": "memory_leak", "start": 45, "duration": 15},
    {"server": "app-01", "type": "high_latency", "start": 70, "duration": 6},
    {"server": "web-01", "type": "downtime", "start": 95, "duration": 4},
]


def _normal_reading(rng, memory_base):
    """One healthy reading with small random noise."""
    return {
        "cpu": round(rng.uniform(25, 55), 1),
        "memory": round(min(75, memory_base + rng.uniform(-3, 3)), 1),
        "latency_ms": round(rng.uniform(80, 180), 1),
        "up": 1,
    }


def _apply_scenario(reading, scenario, minute, rng):
    """Change a reading if a scenario is active at this minute."""
    offset = minute - scenario["start"]
    kind = scenario["type"]
    if kind == "cpu_spike":
        reading["cpu"] = round(rng.uniform(92, 99), 1)
    elif kind == "memory_leak":
        # memory climbs steadily from 91% until it is almost full
        reading["memory"] = round(min(99.5, 91 + offset * 0.6), 1)
    elif kind == "high_latency":
        reading["latency_ms"] = round(rng.uniform(600, 950), 1)
    elif kind == "downtime":
        # The server is down, so no CPU, memory or latency reading arrives.
        reading["up"] = 0
        reading["cpu"] = None
        reading["memory"] = None
        reading["latency_ms"] = None
    return reading


def generate_metrics(minutes=120, scenarios=None, seed=42, noise_spikes=True,
                     start_time=None):
    """
    Build a table of metrics.

    Returns a pandas DataFrame with columns:
    time, minute, server, cpu, memory, latency_ms, up
    """
    if minutes <= 0:
        raise ValueError("minutes must be a positive number")
    rng = random.Random(seed)
    scenarios = DEFAULT_SCENARIOS if scenarios is None else scenarios
    start_time = start_time or datetime(2026, 12, 1, 9, 0)

    # Short noise spikes (1-2 minutes above 90% CPU). A good alert engine
    # ignores them because they do not last long enough.
    spikes = set()
    if noise_spikes and minutes >= 10:
        for server in SERVERS:
            for _ in range(2):
                m = rng.randint(5, minutes - 3)
                for k in range(rng.randint(1, 2)):
                    spikes.add((server, m + k))

    rows = []
    for server in SERVERS:
        memory_base = rng.uniform(45, 60)
        for minute in range(minutes):
            reading = _normal_reading(rng, memory_base)
            if (server, minute) in spikes:
                reading["cpu"] = round(rng.uniform(91, 96), 1)
            for sc in scenarios:
                if sc["server"] == server and sc["start"] <= minute < sc["start"] + sc["duration"]:
                    reading = _apply_scenario(reading, sc, minute, rng)
            rows.append({
                "time": start_time + timedelta(minutes=minute),
                "minute": minute,
                "server": server,
                **reading,
            })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = generate_metrics()
    print(df.head(10))
    print(f"\n{len(df)} readings for {df['server'].nunique()} servers")
