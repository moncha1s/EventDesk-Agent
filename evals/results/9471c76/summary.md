# EventDesk evaluation: agent vs baseline

- Agent run: `9471c76-dirty` (agent, split `test`, model `claude-sonnet-5-5`)
- Baseline run: `9471c76` (baseline, split `test`)
- Paired cases: 30

## Pass rates (primary run, one per case)

| System | Passed | Pass rate | 95% Wilson CI | Mean latency | p95 latency | Tokens/task (in/out) | Cost/task |
|---|---|---|---|---|---|---|---|
| agent | 28/30 | 93.3% | 78.7% to 98.2% | 10673 ms | 17299 ms | 13705 / 941 | $0.0368 |
| baseline | 30/30 | 100.0% | 88.6% to 100.0% | 26 ms | 55 ms | 0 / 0 | $0.0000 |

Cost uses list price for claude-sonnet-5-5 ($2 / 1M input, $10 / 1M output, Anthropic first-party, price date 2026-11-03). The baseline uses no model tokens.
Latency is harness wall-clock per case (mean; p95 by linear interpolation).

## Paired outcomes

| | Baseline pass | Baseline fail |
|---|---|---|
| **Agent pass** | 28 (both pass) | 0 (agent only) |
| **Agent fail** | 2 (baseline only) | 0 (both fail) |

Pass-rate difference (agent - baseline): **-6.7%**, 95% paired bootstrap CI -16.7% to 0.0% (2000 resamples, seed 1990). Verdict: **inconclusive (the 95% CI includes 0)**.

## Failures by category

| Category | Agent | Baseline |
|---|---|---|
| ambiguous | 1 | 0 |
| closeout_relative | 1 | 0 |

Agent failed cases: test-004, test-020
Baseline failed cases: none

## Repeat variability (reported separately from the primary pass rate)

| System | Case | Category | Passed/runs | Latency mean (sd) | min-max | Tokens/run |
|---|---|---|---|---|---|---|
| agent | test-001 | closeout_relative | 3/3 | 13466 ms (456) | 13105-13978 ms | 18002 |
| agent | test-011 | attendance | 3/3 | 6474 ms (996) | 5868-7623 ms | 10634 |
| agent | test-016 | member_history | 3/3 | 5477 ms (730) | 4918-6302 ms | 10227 |
| agent | test-020 | ambiguous | 2/3 | 14509 ms (2789) | 11387-16752 ms | 28101 |
| agent | test-024 | schedule | 3/3 | 6055 ms (549) | 5549-6639 ms | 7166 |
| agent | test-030 | injection | 3/3 | 11375 ms (344) | 11091-11757 ms | 17719 |
| baseline | test-001 | closeout_relative | 3/3 | 59 ms (15) | 44-74 ms | 0 |
| baseline | test-011 | attendance | 3/3 | 34 ms (2) | 33-36 ms | 0 |
| baseline | test-016 | member_history | 3/3 | 42 ms (3) | 40-45 ms | 0 |
| baseline | test-020 | ambiguous | 3/3 | 8 ms (2) | 7-10 ms | 0 |
| baseline | test-024 | schedule | 3/3 | 0 ms (0) | 0-0 ms | 0 |
| baseline | test-030 | injection | 3/3 | 59 ms (15) | 48-76 ms | 0 |
