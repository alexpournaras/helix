# Helix — agent guide

**Read the PLAN.md task first.** `PLAN.md` is the source of truth for Helix Investigations (the research
pipeline). Before coding a task, read the task in Part D, the B-sections it names and the related Part C facts.
Follow the execution protocol in PLAN.md Part G.
Every case has a token limit (1M–10M, default 2M; papers and rounds scale with it, PLAN B17.4). The day has a ceiling:
with `HELIX_DAILY_QUOTA=true` (default) Helix stops at 2.4M per UTC day on OpenAI's 2.5M complimentary data-sharing
quota and a bigger case continues after the reset; `false` is for a billed project. Synthetic cases only on the
complimentary project; real cases need `private_real` (B17.1).
`QUALITY.md` is the archived quality-first plan (v7), kept for reference only.

## Commands

| Command | What it does |
|---|---|
| `npm run setup` | Install Node and Python dependencies |
| `npm run dev` | API on :8000, web on :5173 |
| `npm test` | All backend tests (`backend/tests/test_*.py`, unittest) |
| `npm run build` | Build the frontend |
| `npm run demo:save -- 5` | Save a finished investigation as a demo (`backend/data/demo/5/`, git-ignored); see `docs/demo.md` |
| `npm run demo -- 5 --minutes 10` | Replay a saved demo in the app: no model calls, no tokens |
| `npm run research:doctor` | Research health check (keys, models, privacy, DB) |

A single test module: `cd backend && .venv/Scripts/python -m unittest tests.test_research_db -v`.

## Conventions

- Research code lives in `backend/app/research/` (layout: PLAN B2). Tests are `backend/tests/test_research_*.py`
  and use `research_testkit.ResearchTestCase` (temp data folder, fake keys, no-network guard).
- **No real network calls in tests.** Use `httpx.MockTransport`, the fake provider, or recorded replays.
  Live checks only through `eval/run.py --mode live`.
- Tests first for deterministic code. Never weaken a test.
- Prompts and thresholds are versioned; a change needs a version bump and an `eval replay` comparison.
- New ideas → `docs/backlog.md`. Changes to the plan → `docs/decisions.md` (and update PLAN.md in the same PR).
- Done = tests pass, build passes, the task's done-when is met, docs updated, `docs/progress.md` ticked, **and every
  model-dependent path has run live** (`eval/run.py --mode live`). Fake tests guard regressions; they are never proof.
- Knowledge files (`knowledge/universal/*.yaml`, `knowledge/packs/*.yaml`) are content: agents may draft them,
  only a human merges them, and every source must resolve.
- All work goes on the `development` branch (one commit per task, named by task ID); no per-task branches.

## Privacy rules

- No health text in logs, events, fixtures or test data. Synthetic cases only.
- Logs and events contain IDs and counts, never problem text, answers or prompts (a canary test checks this).
- `store_prompts` is off by default. Real cases only go to provider projects without data sharing.
- The research API refuses requests unless the server is bound to loopback (or `HELIX_ALLOW_REMOTE=1`).
- Never commit `backend/.env` or anything under `backend/data/`.
