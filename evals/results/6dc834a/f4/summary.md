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

## Repeat variability (reported separately from the primary pass rate)

| System | Case | Category | Passed/runs | Latency mean (sd) | min-max | Tokens/run |
|---|---|---|---|---|---|---|
| agent | f4-01 | tool_error | 3/3 | 16399 ms (1642) | 15084-18239 ms | 26298 |
| agent | f4-02 | tool_error | 1/3 | 13178 ms (2155) | 10730-14789 ms | 17449 |
| agent | f4-06 | timeout | 3/3 | 21375 ms (779) | 20495-21979 ms | 29838 |
| agent | f4-11 | bad_data | 3/3 | 8569 ms (754) | 7714-9138 ms | 15295 |
| agent | f4-14 | bad_data | 3/3 | 8333 ms (576) | 7714-8854 ms | 13160 |
| baseline | f4-01 | tool_error | 3/3 | 8339 ms (1426) | 7428-9982 ms | 18049 |
| baseline | f4-02 | tool_error | 2/3 | 157925 ms (251374) | 9304-448159 ms | 17280 |
| baseline | f4-06 | timeout | 2/3 | 12586 ms (940) | 11929-13663 ms | 25952 |
| baseline | f4-11 | bad_data | 3/3 | 7609 ms (464) | 7177-8100 ms | 21054 |
| baseline | f4-14 | bad_data | 3/3 | 12616 ms (351) | 12406-13021 ms | 20615 |
