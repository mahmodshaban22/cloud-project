"""
report.py - Service level summary and incident report (owner: Mariam Adous)

uptime_summary: how long each server was up, compared with the uptime
                target (the SLA idea from Chapter 1).
build_report:   one HTML page with the service level and every incident.
                Open it in a browser; print it to save it as PDF.
"""

from html import escape


def uptime_summary(df, target=99.9):
    """One row per server: minutes measured, minutes down, uptime % and result."""
    s = df.groupby("server")["up"].agg(minutes="count", up_minutes="sum").reset_index()
    s["minutes_down"] = s["minutes"] - s["up_minutes"]
    s["uptime_%"] = (100 * s["up_minutes"] / s["minutes"]).round(2)
    s["target_%"] = target
    s["target_met"] = ["Yes" if u >= target else "No" for u in 100 * s["up_minutes"] / s["minutes"]]
    return s.drop(columns="up_minutes")


def _table(df):
    head = "".join(f"<th>{escape(str(c))}</th>" for c in df.columns)
    rows = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>"
                   for row in df.itertuples(index=False))
    return f"<table><tr>{head}</tr>{rows}</table>"


def build_report(incidents, uptime):
    """Return the incident report as an HTML text."""
    parts = []
    for _, r in incidents.iterrows():
        steps = "".join(f"<li>{escape(x)}</li>" for x in r["investigation_steps"].split("\n"))
        parts.append(
            f"<h2>#{r['id']} {escape(r['server'])}: {escape(r['alert'])} ({escape(r['status'])})</h2>"
            f"<p><b>Alert (observed):</b> peak {r['peak_value']}, threshold {escape(r['threshold'])}. "
            f"Started {r['started_at']}, detected {r['detected_at']}, last seen {r['ended_at']}.</p>"
            f"<p><b>Likely cause (not confirmed):</b> {escape(r['likely_cause'])}</p>"
            f"<p><b>Investigation steps:</b></p><ol>{steps}</ol>")
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'><title>Incident report</title><style>"
            "body{font-family:Arial,sans-serif;max-width:800px;margin:30px auto;line-height:1.5}"
            "table{border-collapse:collapse}td,th{border:1px solid #999;padding:4px 10px;text-align:left}"
            "h2{font-size:18px;margin-top:28px}</style></head><body>"
            "<h1>Incident report</h1><p>Synthetic data for fictional servers.</p>"
            f"<h2>Service level</h2>{_table(uptime)}{''.join(parts)}</body></html>")
