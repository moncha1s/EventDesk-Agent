# Eval results

Each folder here is named `<short sha>` or `<short sha>-dirty`, which is the commit the run was made from. A `-dirty` label means the run happened with uncommitted changes on top of that commit.

The commit history was cleaned up later (commit messages only, no code changes), so every hash changed. The matching trees in the table below prove the code is the same. Use the table to find the current commit for any folder name or any sha recorded inside a `summary.json`.

| Folder or label | Original commit | Current commit (short) | Commit subject | Same code (tree match) |
|---|---|---|---|---|
| 9aae49f-dirty | 9aae49f | f038dfc | WS2: Claude agent loop with planning, replanning, allowlists, tracing | yes |
| f18179c-dirty | f18179c | 0056bf7 | Contracts: record WS2 as-built agent run and SSE shapes | yes |
| 9471c76 | 9471c76 | ae3203f | Design freeze: README, one-command agent and eval entry points | yes |
| 6dc834a | 6dc834a | 94371ad | Held-out results and feature experiment tooling (F4, F6, F7) | yes |
| 93a52f3 | 93a52f3 | 26dc6bb | F7 results: step-type breakdown; batch_reads did not reduce round-trips | yes |
| 3f3ab87 (sha recorded in some repeats/summary.json files) | 3f3ab87 | 541d61e | Evidence: Google Calendar connected (API route + live agent schedule query) | yes |

Some `repeats/summary.json` files under `6dc834a/f4` and `93a52f3/f6` record sha `3f3ab87` (labeled `3f3ab87-dirty`), so those repeats were run on top of the later commit even though they sit in an older folder.

## What is in each folder

- `9aae49f-dirty/agent-dev` holds an early dev run of the agent (cases and summary).
- `f18179c-dirty/baseline-dev` holds an early dev run of the baseline, with repeats, plus a top level summary.
- `9471c76/agent-test` and `9471c76/baseline-test` hold the held-out test runs for the agent and the baseline, each with cases, repeats and a summary. `9471c76/summary.md` and `summary.json` compare the two.
- `6dc834a/f4` holds the F4 planning experiment, with `agent` and `agent-noplan` runs, their repeats, and the summary files.
- `6dc834a/f7` holds the F7 batch_reads comparison, with `agent-before` and `agent-after` runs and the F7 summary.
- `93a52f3/f6` holds the F6 safety configs (`agent`, `agent-f6-none`, `agent-noallow`, `agent-nogate`, `agent-noguard`), plus `adjudication.md`, the F6 summaries and the repeats summary.
