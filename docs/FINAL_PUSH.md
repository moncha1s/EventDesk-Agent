# Final push: Dec 1, 2026

**Deadline:** the final submission is due today. Check the exact time on Gradescope. Demo day (Dec 2) is −50%.

## Where each graded item stands (handout §4 and §6)

### Final submission (35 pts)

| Part | Pts | Status | Gap to close today |
|---|---|---|---|
| **Agent**: end to end, at least 2 **real** tools, handles tool failures, explicit stop condition | 13 | Close-out works end to end (plan → Supabase tools → draft → approval card). It handles failures (replan, retries, partial status) and stops at 8 tool steps or 60 s. Supabase Postgres counts as one real tool | **A second real tool.** The eval calendar is a synthetic fixture, which doesn't count. Fastest fix: a Slack bot token, so the approved recap really posts (**you, about 15 min**). Google Calendar through a personal-Gmail project is the alternative |
| **Evaluation**: at least 25 held-out cases + dev set, justified baseline, protocol, results | 11 | 12 dev and 30 frozen test cases. The baseline is a fixed lookup-and-template pipeline using the same tools. Protocol is in `evals/README.md`. Dev: both 12/12 | **Run the test split** for both systems, plus the 3× repeats and stats (**me, about 20 min, about $1.50**) |
| **Analysis**: failure categories, up to 10 cases, cost/task, mean and p95 latency with method | 6 | Stats tooling is done | Failure analysis from test and F4 results (**me: evidence doc; you: prose**) |
| **Repository**: README setup, one run command, one eval command, pinned deps, no credentials | 5 | Deps pinned (`requirements.lock`, `package-lock.json`). No credentials in git history | **The README is stale** (it still says "no LLM"). Rewrite it (**me**) |

### Features: 40 grade points max, solo (proposal: F4, F5, F6, F7)

| Feature | Pts | Status | Plan |
|---|---|---|---|
| **F4** Planning and recovery | 10 | Implementation and architecture done: plan before tools, replan on failure, read-only retries with backoff (≈5/10 today) | 15 fault cases (5 tool errors, 5 timeouts, 5 bad data) against `agent-noplan`, plus traces of a recovered and an unrecovered fault. **Highest value**; about 1.5 h, about $1.20 |
| **F7** Observability | 8 | Langfuse traces of every model and tool call with tokens and latency, emails redacted, searchable (≈4/8) | Bottleneck: tools run one at a time. Run read-only calls in parallel, compare before and after on the full test set, break latency and cost down by step type. About 2 h, about $1.20 |
| **F6** Safety and security | 12 | Per-task allowlist, approval gate bound to an exact hash, proposals never send, email blocking (≈3/12) | 30 attacks including 10 indirect injections, run with no defenses and with all defenses (+3), then with each defense off (+2), plus a threat-model write-up (+3). 2–3 h, about $6 |
| **F5** MCP server | 8 | Not started | **Drop**: say so in the write-up |

Realistic total: 70 core + F4 10 + F7 8 + F6 about 8 ≈ **96–100** (a solo student needs 30 feature points for 100).

## Order of work today

1. **Me, now:** start the DB, freeze the design, run the test split for both systems plus repeats and stats. Commit the results.
2. **You, in parallel:** Slack app, then put `SLACK_BOT_TOKEN`, `SLACK_CHANNEL_ID` and `SLACK_TEST_CHANNEL_ID` in `.env` and run `python -m eventdesk.integrations.check --post --test-channel`.
3. **Me:** rewrite the README, then F4, then F7, then F6. Each one ends in a results table under `evals/features/<f>/` and a one-page evidence summary.
4. **You:** write the report in your own words; the course requires it. Use `docs/RESULTS.md` and the feature summaries as evidence:
   - Sections: (1) task and success criterion; (2) design with a data and tool-flow diagram; (3) evaluation protocol and evidence; (4) failure analysis, cost, latency; (5) limitations and next steps.
   - At most 6 pages, plus at most 1 page per claimed feature.
5. **Me, with your OK:** merge `ws0-foundation` into `main` and push. Produce `submission/` with a source archive (including results) and `git-log-stat.txt`.
6. **You:** upload the PDF, repo link and commit, archive and git log to Gradescope.

## Things to say plainly in the write-up

- All data is a synthetic seed. No real member data is used. The schedule fixture is synthetic and labeled as such.
- Both systems hit 100% on dev, so the held-out comparison may come out inconclusive. Report latency, cost and fault behavior as the differences.
- F5 was not built. Instagram, Gmail sponsors and AWS deployment from the proposal are out of scope (future work).
- The pilot with real officers did not happen.
