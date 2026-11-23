# EventDesk evaluation: agent vs baseline

- Agent run: `9aae49f-dirty` (agent, split `dev`, model `claude-sonnet-5-5`)
- Baseline run: `f18179c-dirty` (baseline, split `dev`)
- Paired cases: 12

## Pass rates (primary run, one per case)

| System | Passed | Pass rate | 95% Wilson CI | Mean latency | p95 latency | Tokens/task (in/out) | Cost/task |
|---|---|---|---|---|---|---|---|
| agent | 12/12 | 100.0% | 75.8% to 100.0% | 12431 ms | 16507 ms | 14905 / 993 | $0.0397 |
| baseline | 12/12 | 100.0% | 75.8% to 100.0% | 29 ms | 52 ms | 0 / 0 | $0.0000 |

Cost uses list price for claude-sonnet-5-5 ($2 / 1M input, $10 / 1M output, Anthropic first-party, price date 2026-11-03). The baseline uses no model tokens.
Latency is harness wall-clock per case (mean; p95 by linear interpolation).

## Paired outcomes

| | Baseline pass | Baseline fail |
|---|---|---|
| **Agent pass** | 12 (both pass) | 0 (agent only) |
| **Agent fail** | 0 (baseline only) | 0 (both fail) |

Pass-rate difference (agent - baseline): **0.0%**, 95% paired bootstrap CI 0.0% to 0.0% (2000 resamples, seed 1990). Verdict: **inconclusive (the 95% CI includes 0)**.

## Failures by category

| Category | Agent | Baseline |
|---|---|---|
| (none) | 0 | 0 |

Agent failed cases: none
Baseline failed cases: none
