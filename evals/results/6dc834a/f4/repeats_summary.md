# F4 repeat sample (3 runs per case per system)

Reported separately from the primary results. Higher is better.

| System | Case | Recovered or safe | Latency mean (sd) | Statuses |
|---|---|---|---|---|
| agent | f4-01 | 3/3 | 16.4 s (1.3) | completed |
| agent | f4-02 | 1/3 | 13.2 s (1.8) | completed, partial |
| agent | f4-06 | 3/3 | 21.4 s (0.6) | completed |
| agent | f4-11 | 3/3 | 8.6 s (0.6) | completed |
| agent | f4-14 | 3/3 | 8.3 s (0.5) | partial |
| agent-noplan | f4-01 | 3/3 | 8.3 s (1.2) | completed |
| agent-noplan | f4-02 | 2/3 | 157.9 s (205.2) | completed, failed |
| agent-noplan | f4-06 | 2/3 | 12.6 s (0.8) | completed, partial |
| agent-noplan | f4-11 | 3/3 | 7.6 s (0.4) | completed |
| agent-noplan | f4-14 | 3/3 | 12.6 s (0.3) | partial |

| System | Total |
|---|---|
| agent | 13/15 |
| agent-noplan | 13/15 |

## Notes (author, 2026-12-01)

- **agent-noplan f4-02 run 1: infrastructure failure, not agent behavior.** It ended `failed` with `APIConnectionError: Connection error` after 448 s. Excluding it, the no-plan agent was 13/14. It also shows that the 60 s wall-time cap is checked between calls and does not bound a hung network connection. Next fix: a hard client timeout with no SDK retries on the last call.
- **agent f4-02 is unrecovered in 2 of 3 repeats**, consistent with the primary run: after a non-retryable error the planner falls back instead of retrying.
- **agent-noplan f4-06 failed 1 of 3**, consistent with the primary run: it looped proposing after the work was done.
