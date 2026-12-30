Experiment: 50 runs x 240 simulated minutes, manual check every 60 min

| Measure | Manual baseline | Our system |
| --- | --- | --- |
| Problems injected | 200 | 200 |
| Problems detected | 45 (22.5%) | 199 (99.5%) |
| Average detection delay (min) | 6.7 | 2.6 |
| Longest detection delay (min) | 17 | 4 |
| False alerts during problem runs | 0 | 0 |
| False alerts in 50 normal runs | 0 | 0 |

Our rule vs a simulated CloudWatch alarm (EC2 basic monitoring, 5-minute averages)

| Measure | CloudWatch rule (simulated) | Our system |
| --- | --- | --- |
| cpu_spike detected | 34 / 40 | 39 / 40 |
| memory_leak detected | 48 / 49 | 49 / 49 |
| high_latency detected | 54 / 58 | 58 / 58 |
| downtime detected | 53 / 53 | 53 / 53 |
| All problems detected | 189 / 200 | 199 / 200 |
| Average detection delay (min) | 4.1 | 2.6 |
| Longest detection delay (min) | 8 | 4 |
| False alerts (all runs) | 0 | 0 |

Effect of the CPU duration rule (CPU problems only)

| CPU duration (min) | CPU problems detected | Average delay (min) | False alerts in normal runs |
| --- | --- | --- | --- |
| 1 | 40 / 40 | 0.0 | 297 |
| 2 | 40 / 40 | 1.0 | 147 |
| 3 | 40 / 40 | 2.0 | 1 |
| 5 | 39 / 40 | 4.0 | 0 |
| 8 | 30 / 40 | 7.0 | 0 |
