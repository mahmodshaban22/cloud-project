"""
experiment.py - Experimental evidence: our system vs the manual baseline

Manual monitoring baseline (definition):
    The administrator logs in once every CHECK_INTERVAL minutes (60 by
    default) and looks at the current values (like the `top` command).
    A problem is noticed only if it is still happening at the moment of a
    check. Checks start at a random minute, because the problem time is
    unknown in advance.

Our system:
    Checks every reading (every minute) and raises an alert when a value
    stays beyond its threshold for the configured duration.

The experiment repeats many random runs, each with random injected
problems, and measures detection rate, detection delay and false alerts.

Run with:  python experiment.py
"""

import random
import statistics

from alerts import default_thresholds, detect_alerts
from generator import SERVERS, generate_metrics

TYPES = {"cpu_spike": "cpu", "memory_leak": "memory", "high_latency": "latency_ms", "downtime": "up"}
CHECK_INTERVAL = 60
RUNS = 50
MINUTES = 240


def random_scenarios(rng, count=4):
    """Random, non-overlapping problems with realistic durations (4-20 min)."""
    scenarios, used = [], []
    while len(scenarios) < count:
        kind = rng.choice(list(TYPES))
        start = rng.randint(10, MINUTES - 30)
        duration = rng.randint(4, 20) if kind != "memory_leak" else rng.randint(8, 25)
        server = rng.choice(SERVERS)
        if any(s == server and abs(start - st) < 30 for s, st in used):
            continue
        used.append((server, start))
        scenarios.append({"server": server, "type": kind, "start": start, "duration": duration})
    return scenarios


def manual_baseline(scenarios, rng):
    """Return (detected count, list of delays) for hourly manual checks."""
    first_check = rng.randint(0, CHECK_INTERVAL - 1)
    checks = range(first_check, MINUTES, CHECK_INTERVAL)
    detected, delays = 0, []
    for sc in scenarios:
        end = sc["start"] + sc["duration"]
        seen = [c for c in checks if sc["start"] <= c < end]
        if seen:
            detected += 1
            delays.append(seen[0] - sc["start"])
    return detected, delays


def our_system(df, scenarios):
    """Match each injected problem to an alert on the same server and metric."""
    alerts = detect_alerts(df, default_thresholds())
    detected, delays, matched = 0, [], set()
    for sc in scenarios:
        metric = TYPES[sc["type"]]
        end = sc["start"] + sc["duration"]
        for idx, a in enumerate(alerts):
            if idx in matched:
                continue
            if a["server"] == sc["server"] and a["metric"] == metric and sc["start"] <= a["start_minute"] < end:
                detected += 1
                delays.append(a["detected_minute"] - sc["start"])
                matched.add(idx)
                break
    false_alerts = len(alerts) - len(matched)
    return detected, delays, false_alerts


def main():
    rng = random.Random(2026)
    totals = {"problems": 0, "sys_det": 0, "man_det": 0, "sys_false": 0}
    sys_delays, man_delays = [], []
    normal_false = 0

    for run in range(RUNS):
        scenarios = random_scenarios(rng)
        df = generate_metrics(minutes=MINUTES, scenarios=scenarios, seed=run)
        d, delays, false = our_system(df, scenarios)
        md, mdelays = manual_baseline(scenarios, rng)
        totals["problems"] += len(scenarios)
        totals["sys_det"] += d
        totals["man_det"] += md
        totals["sys_false"] += false
        sys_delays += delays
        man_delays += mdelays

        # Normal run: same noise, no injected problems -> should give 0 alerts
        normal = generate_metrics(minutes=MINUTES, scenarios=[], seed=1000 + run)
        normal_false += len(detect_alerts(normal, default_thresholds()))

    p = totals["problems"]
    rows = [
        ("Problems injected", f"{p}", f"{p}"),
        ("Problems detected", f"{totals['man_det']} ({100 * totals['man_det'] / p:.1f}%)",
         f"{totals['sys_det']} ({100 * totals['sys_det'] / p:.1f}%)"),
        ("Average detection delay (min)",
         f"{statistics.mean(man_delays):.1f}" if man_delays else "n/a",
         f"{statistics.mean(sys_delays):.1f}"),
        ("Longest detection delay (min)",
         f"{max(man_delays)}" if man_delays else "n/a", f"{max(sys_delays)}"),
        ("False alerts during problem runs", "0", f"{totals['sys_false']}"),
        (f"False alerts in {RUNS} normal runs", "0", f"{normal_false}"),
    ]
    print(f"Experiment: {RUNS} runs x {MINUTES} simulated minutes, manual check every {CHECK_INTERVAL} min\n")
    print("| Measure | Manual baseline | Our system |")
    print("| --- | --- | --- |")
    for r in rows:
        print(f"| {r[0]} | {r[1]} | {r[2]} |")


if __name__ == "__main__":
    main()
