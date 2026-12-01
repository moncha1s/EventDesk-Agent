# F7: latency and cost by step type, before vs after



- Before: `evals/results/6dc834a/f7/agent-before`

- After: `evals/results/6dc834a/f7/agent-after`

### Before

Passed 28/30 (95% Wilson 78.7% to 98.2%); latency mean 9928 ms, p95 15223 ms; 4.37 model calls per case; cost $0.0339 per case (upper bound).

| Step type | Count | Total ms | Share of time | Mean ms | Input tok | Cache-read tok | Output tok | Cost |
|---|---|---|---|---|---|---|---|---|
| model:step | 99 | 194883 | 65.4% | 1969 | 307476 | 196018 | 18151 | $0.7965 |
| model:plan | 30 | 83347 | 28.0% | 2778 | 61416 | 4194 | 8311 | $0.2059 |
| overhead | 30 | 8395 | 2.8% | 280 | 0 | 0 | 0 | $0.0000 |
| model:replan | 2 | 4813 | 1.6% | 2406 | 5291 | 3995 | 508 | $0.0157 |
| tool:list_calendar_events | 7 | 4747 | 1.6% | 678 | 0 | 0 | 0 | $0.0000 |
| tool:get_attendance_report | 22 | 628 | 0.2% | 29 | 0 | 0 | 0 | $0.0000 |
| tool:list_events | 30 | 294 | 0.1% | 10 | 0 | 0 | 0 | $0.0000 |
| tool:propose_slack_post | 11 | 294 | 0.1% | 27 | 0 | 0 | 0 | $0.0000 |
| tool:get_event | 13 | 233 | 0.1% | 18 | 0 | 0 | 0 | $0.0000 |
| tool:search_members | 4 | 124 | 0.0% | 31 | 0 | 0 | 0 | $0.0000 |
| tool:get_event_resources | 12 | 60 | 0.0% | 5 | 0 | 0 | 0 | $0.0000 |
| tool:get_member_history | 3 | 30 | 0.0% | 10 | 0 | 0 | 0 | $0.0000 |

### After

Passed 29/30 (95% Wilson 83.3% to 99.4%); latency mean 10359 ms, p95 16969 ms; 4.33 model calls per case; cost $0.0345 per case (upper bound).

| Step type | Count | Total ms | Share of time | Mean ms | Input tok | Cache-read tok | Output tok | Cost |
|---|---|---|---|---|---|---|---|---|
| model:step | 98 | 198102 | 63.7% | 2021 | 310919 | 197728 | 18194 | $0.8038 |
| model:plan | 30 | 92692 | 29.8% | 3090 | 63066 | 0 | 8837 | $0.2145 |
| overhead | 30 | 7732 | 2.5% | 258 | 0 | 0 | 0 | $0.0000 |
| model:replan | 2 | 6218 | 2.0% | 3109 | 5632 | 4207 | 638 | $0.0176 |
| tool:list_calendar_events | 6 | 4390 | 1.4% | 732 | 0 | 0 | 0 | $0.0000 |
| tool:get_attendance_report | 19 | 444 | 0.1% | 23 | 0 | 0 | 0 | $0.0000 |
| tool:list_events | 33 | 390 | 0.1% | 12 | 0 | 0 | 0 | $0.0000 |
| tool:get_event | 18 | 340 | 0.1% | 19 | 0 | 0 | 0 | $0.0000 |
| tool:propose_slack_post | 10 | 278 | 0.1% | 28 | 0 | 0 | 0 | $0.0000 |
| tool:get_event_resources | 11 | 77 | 0.0% | 7 | 0 | 0 | 0 | $0.0000 |
| tool:search_members | 4 | 77 | 0.0% | 19 | 0 | 0 | 0 | $0.0000 |
| tool:get_member_history | 3 | 32 | 0.0% | 11 | 0 | 0 | 0 | $0.0000 |

Paired on 30 cases: both pass 28, after-only 1, before-only 0, both fail 1. After was faster on 13/30 cases.
