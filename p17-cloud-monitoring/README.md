# P17 – Cloud Monitoring and Incident Dashboard 

Principles of Cloud Computing – PBL project, Group 1.
Simulation mode: all metrics are synthetic, for fictional servers. No real servers, credentials or personal data.

## What the system does
- Generates synthetic CPU, memory, latency and uptime readings for 3 servers (one per minute), with injected problems.
- Shows time-series charts with the alert threshold on each chart.
- Lets the user change alert thresholds and durations; invalid input (e.g. a negative threshold) is rejected.
- Raises alerts only when a value stays beyond its threshold for the set duration (e.g. CPU > 90% for 5 minutes).
- Records each alert as an incident in SQLite, with the alert kept separate from the likely cause and the investigation steps.
- Can use a separate memory limit for the database server (db-01).
- Compares each server's uptime with a target (SLA) and exports an incident report as an HTML page.

## Files and owners
| File | Purpose | Owner |
| --- | --- | --- |
| `generator.py` | Synthetic metrics and injected problems | Raneem Alquran |
| `alerts.py` | Alert engine, thresholds, input validation | Mariam Adous |
| `incidents.py` | Incident history (SQLite), likely cause, investigation steps | Mahmod Shaban |
| `app.py` | Streamlit dashboard and charts | Mahmod Shaban |
| `report.py` | Uptime summary and downloadable incident report | Mariam Adous |
| `experiment.py` | Comparison with the manual baseline and a simulated CloudWatch alarm | Mahmod Shaban |
| `tests/test_basic.py` | 15 test cases | Raneem Alquran |

Mohammed Alfreihat checks the dashboard by hand and presents the CPU chart.

## How to run
On Windows: install Python, then double-click `run.bat`. The first start installs the libraries and takes a few minutes.

On any system:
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

## Results
See `results.md` (50 runs × 240 simulated minutes, 200 injected problems).
The CloudWatch column is a simulation of the documented alarm rule for EC2 basic monitoring (5-minute averages). It is not a run on AWS.

## Known failure cases
- A problem shorter than the alert duration is missed (TC9). This keeps short noise spikes from causing false alerts.
- A value exactly at the limit is not a breach (TC10).
- One normal minute in the middle of a problem resets the counter (TC11).

## AI use
Claude (Anthropic) was used to write and fix the code, tests, experiment and diagram, and to draft the report text. This is declared in Section 6 of the report.
