# P17 – Cloud Monitoring and Incident Dashboard (Prototype)

Principles of Cloud Computing – PBL project, Group 1.
Simulation mode: all metrics are synthetic, for fictional servers. No real servers, credentials or personal data.

## What the prototype does
- Generates synthetic CPU, memory, latency and uptime readings for 3 servers (one per minute), with injected problems.
- Shows time-series charts with the alert threshold on each chart.
- Lets the user change alert thresholds and durations; invalid input (e.g. a negative threshold) is rejected.
- Raises alerts only when a value stays beyond its threshold for the set duration (e.g. CPU > 90% for 5 minutes).
- Records each alert as an incident in SQLite, with the alert kept separate from the likely cause and the investigation steps.

## Files and owners
| File | Purpose | Owner |
| --- | --- | --- |
| `generator.py` | Synthetic metrics and injected problems | Raneem Alquran |
| `alerts.py` | Alert engine, thresholds, input validation | Mariam Adous |
| `incidents.py` | Incident history (SQLite), likely cause, investigation steps | Mahmod Shaban |
| `app.py` | Streamlit dashboard and charts | Mohammed Alfreihat |
| `experiment.py` | Baseline comparison experiment | All members |
| `tests/test_basic.py` | Preliminary test cases | All members |

## How to run
1. Install Python 3.10 or newer.
2. Open a terminal in this folder and install the libraries:
   `pip install -r requirements.txt`
3. Start the dashboard:
   `streamlit run app.py`
   Then open http://localhost:8501 in the browser.
4. Run the tests:
   `python -m pytest -v`
5. Run the baseline experiment:
   `python experiment.py`

## Manual monitoring baseline (definition)
The administrator checks the servers manually once every 60 minutes (for example with the `top` command) and sees only the current values. A problem is noticed only if it is still happening at the moment of a check. The first check happens at a random minute.

## Preliminary results
See `results.md` (50 runs × 240 simulated minutes, 200 injected problems).
Known limitation: a problem shorter than the alert duration (e.g. a 4-minute CPU spike with a 5-minute rule) is not alerted. This is the trade-off that keeps short noise spikes from causing false alerts.

## AI use
Parts of this prototype were drafted with the help of Claude (Anthropic). This is declared in Section 6 of the report.
