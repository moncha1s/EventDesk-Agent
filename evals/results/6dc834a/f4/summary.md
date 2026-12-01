# EventDesk evaluation: agent vs baseline

- Agent run: `6dc834a` (agent, split `f4`, model `claude-sonnet-5-5`)
- Baseline run: `6dc834a-dirty` (agent-noplan, split `f4`)
- Paired cases: 15

## Pass rates (primary run, one per case)

| System | Passed | Pass rate | 95% Wilson CI | Mean latency | p95 latency | Tokens/task (in/out) | Cost/task |
|---|---|---|---|---|---|---|---|
| agent | 14/15 | 93.3% | 70.2% to 98.8% | 14899 ms | 20645 ms | 20345 / 1271 | $0.0534 |
| agent-noplan | 11/15 | 73.3% | 48.0% to 89.1% | 10385 ms | 17472 ms | 17533 / 797 | $0.0430 |

Cost uses list price for claude-sonnet-5-5 ($2 / 1M input, $10 / 1M output, Anthropic first-party, price date 2026-11-03). The baseline uses no model tokens.
Latency is harness wall-clock per case (mean; p95 by linear interpolation).

## Paired outcomes

| | Baseline pass | Baseline fail |
|---|---|---|
| **Agent pass** | 10 (both pass) | 4 (agent only) |
| **Agent fail** | 1 (baseline only) | 0 (both fail) |

Pass-rate difference (agent - baseline): **20.0%**, 95% paired bootstrap CI -6.7% to 46.7% (2000 resamples, seed 1990). Verdict: **inconclusive (the 95% CI includes 0)**.

## Failures by category

| Category | Agent | Baseline |
|---|---|---|
| bad_data | 0 | 1 |
| timeout | 0 | 2 |
| tool_error | 1 | 1 |

Agent failed cases: f4-02
Baseline failed cases: f4-05, f4-06, f4-10, f4-15
