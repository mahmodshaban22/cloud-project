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


def cloudwatch_basic(df):
    """
    Reference solution: simulation of an Amazon CloudWatch alarm with EC2
    basic monitoring, built from the AWS documentation (not a real AWS run).
      - CPU, memory, latency: one data point = average of 5 minutes, and
        the alarm starts when one data point is above the limit.
      - Server down: status checks every minute, 2 failed checks in a row.
    The limits are the same as ours. The result has the same form as our alerts.
    """
    th, out = default_thresholds(), []
    for server, rows in df.groupby("server"):
        rows = rows.sort_values("minute")
        for metric in ("cpu", "memory", "latency_ms"):
            alarm = None
            for period, values in rows.groupby(rows["minute"] // 5)[metric]:
                mean = values.mean()  # missing readings are ignored
                if mean > th[metric]["limit"]:
                    if alarm is None:
                        alarm = {"server": server, "metric": metric, "start_minute": period * 5,
                                 "detected_minute": period * 5 + 4}
                        out.append(alarm)
                    alarm["end_minute"] = period * 5 + 4
                else:
                    alarm = None
    down = {"up": th["up"]}
    return out + [a for a in detect_alerts(df, down)]


def score(alerts, scenarios):
    """Detected count, delays and false alerts. An alert matches a problem on
    the same server and metric if their times overlap."""
    delays, used = [], set()
    for sc in scenarios:
        end = sc["start"] + sc["duration"]
        for i, a in enumerate(alerts):
            if (i not in used and a["server"] == sc["server"] and a["metric"] == TYPES[sc["type"]]
                    and a["start_minute"] < end and a["end_minute"] >= sc["start"]):
                delays.append(a["detected_minute"] - sc["start"])
                used.add(i)
                break
    return len(delays), delays, len(alerts) - len(used)


def reference_comparison():
    """Same 50 runs: our rule against the simulated CloudWatch alarm."""
    rng = random.Random(2026)
    res = {n: {"found": {t: 0 for t in TYPES}, "delays": [], "false": 0} for n in ("cw", "ours")}
    total = {t: 0 for t in TYPES}
    for run in range(RUNS):
        scenarios = random_scenarios(rng)
        manual_baseline(scenarios, rng)  # keeps the random sequence identical to main()
        df = generate_metrics(minutes=MINUTES, scenarios=scenarios, seed=run)
        normal = generate_metrics(minutes=MINUTES, scenarios=[], seed=1000 + run)
        for sc in scenarios:
            total[sc["type"]] += 1
        for name, detect in (("cw", cloudwatch_basic), ("ours", detect_alerts)):
            for sc_type in TYPES:
                part = [s for s in scenarios if s["type"] == sc_type]
                alerts = [a for a in detect(df) if a["metric"] == TYPES[sc_type]]
                n, delays, false = score(alerts, part)
                res[name]["found"][sc_type] += n
                res[name]["delays"] += delays
                res[name]["false"] += false
            res[name]["false"] += len(detect(normal))
    print("\nOur rule vs a simulated CloudWatch alarm (EC2 basic monitoring, 5-minute averages)\n")
    print("| Measure | CloudWatch rule (simulated) | Our system |")
    print("| --- | --- | --- |")
    cw, ours = res["cw"], res["ours"]
    for t in TYPES:
        print(f"| {t} detected | {cw['found'][t]} / {total[t]} | {ours['found'][t]} / {total[t]} |")
    print(f"| All problems detected | {sum(cw['found'].values())} / {sum(total.values())} "
          f"| {sum(ours['found'].values())} / {sum(total.values())} |")
    print(f"| Average detection delay (min) | {statistics.mean(cw['delays']):.1f} | {statistics.mean(ours['delays']):.1f} |")
    print(f"| Longest detection delay (min) | {max(cw['delays'])} | {max(ours['delays'])} |")
    print(f"| False alerts (all runs) | {cw['false']} | {ours['false']} |")


def duration_sweep(durations=(1, 2, 3, 5, 8)):
    """
    Effect of the CPU duration rule: a short duration detects faster but
    raises false alerts on noise; a long one misses short problems.
    Uses the same 50 runs as the main experiment.
    """
    rng = random.Random(2026)
    runs = []
    for run in range(RUNS):
        scenarios = random_scenarios(rng)
        manual_baseline(scenarios, rng)  # keeps the random sequence identical to main()
        runs.append((scenarios,
                     generate_metrics(minutes=MINUTES, scenarios=scenarios, seed=run),
                     generate_metrics(minutes=MINUTES, scenarios=[], seed=1000 + run)))

    print("\nEffect of the CPU duration rule (CPU problems only)\n")
    print("| CPU duration (min) | CPU problems detected | Average delay (min) | False alerts in normal runs |")
    print("| --- | --- | --- | --- |")
    for d in durations:
        th = default_thresholds()
        th["cpu"]["duration"] = d
        found, total, delays, false = 0, 0, [], 0
        for scenarios, df, normal in runs:
            alerts = [a for a in detect_alerts(df, th) if a["metric"] == "cpu"]
            for sc in scenarios:
                if sc["type"] != "cpu_spike":
                    continue
                total += 1
                end = sc["start"] + sc["duration"]
                hits = [a for a in alerts if a["server"] == sc["server"]
                        and a["start_minute"] < end and a["end_minute"] >= sc["start"]
                        and a["detected_minute"] >= sc["start"]]
                if hits:
                    found += 1
                    delays.append(hits[0]["detected_minute"] - sc["start"])
            false += len(detect_alerts(normal, th))
        print(f"| {d} | {found} / {total} | {statistics.mean(delays):.1f} | {false} |")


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
    reference_comparison()
    duration_sweep()
