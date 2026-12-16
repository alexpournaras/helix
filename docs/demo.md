# Demo replay

Shows a finished investigation again as if it were running live. It uses no AI calls, no tokens and no internet
research, so you can show Helix to someone as often as you like.

## Quick start

```
npm run demo:save -- 5            # once: save investigation 5 as a demo
npm run demo -- 5                 # play it, about 10 minutes
npm run demo -- 5 --minutes 5     # shorter (1 to 120 minutes)
```

Open the Web address it prints. With only one demo saved, `npm run demo` is enough. It can run next to the normal app
(`npm run dev`), and different demos can run at the same time. Stop it with Ctrl+C.

The length doesn't include the time you spend on the questions and the plan.

## Showing it

1. The "new research" page opens with the recorded problem filled in (Investigations → Start new research). Press
   **Start research**.
2. Helix stops at the questions, with the recorded answers filled in. Press **Send answers**.
3. It stops at the plan, with the removed explanations already unticked. Press **Start the search**.
4. The rest plays by itself until the report opens. The Advanced view works too.

The bar at the bottom always says "Demo replay". Its buttons:

| Button | What it does |
|---|---|
| Pause / Play | Stops and continues the replay |
| 1× | Speed: 1×, 2×, 4× |
| Previous stage | To the start of the stage before, also from round 2 back into round 1, and from the finished report |
| Next stage | To the next stage, or past the questions or the plan |
| Report | Straight to the finished report |
| Restart | Back to the empty "new research" page |

## Making another demo

1. Run an investigation to the end, with "This is a made-up test case" ticked. Only this step uses tokens.
2. Save it with the number from its address (`/investigations/7` is 7): `npm run demo:save -- 7`
3. Play it: `npm run demo -- 7`

Every demo has its own folder, so saving one doesn't touch the others. Saving the same number again replaces that demo,
for example after its report changed. The old copy is replaced only when the new one is complete. Stop the demo before
you save it again.

To delete a demo, delete `backend/data/demo/7/` and `backend/data/demo/7.wording.json`.

## Changing the texts

The first save writes `backend/data/demo/7.wording.json` with the texts as they are:

- `title`: the name of the investigation;
- `answers`: what was answered to each question (the questions are listed above them, for reference only);
- `removed`: why an explanation was taken out of the plan.

Edit the texts (not the keys before the colon), stop the demo, then run `npm run demo:save -- 7` again. The new texts
also appear where the plan and the Notes repeat them. The real investigation isn't changed.

Keep the meaning: the recorded research and report were made from the original answers.

## Before you show it

- The demo shows everything in the investigation: the problem, the answers and the reasons. Only made-up cases can be
  saved, but Helix goes by the tick box, so check the texts yourself.
- It is a recording. Other answers or another plan don't change what follows.

## How it works

| Part | Where |
|---|---|
| Saving, the timeline, the player and its API (`/api/demo`) | `backend/app/demo.py` |
| The command: picks the demo, empties the API keys, starts the app on the demo's folder | `scripts/demo.mjs` |
| The bar | `src/components/DemoBar.jsx`, `src/styles/demo.css` |
| Tests | `backend/tests/test_demo.py` |

**Saving** copies the investigation's rows, the articles it used and its Notes to `recording.sqlite3` and
`literature.db` in the demo's folder. Prompts and raw model answers are left out. Nothing in `backend/data/` goes to Git.

**The timeline.** The database keeps the final state of each row, so `Recording` works out when a row appeared or
changed from the saved times of the tasks, events and checks: a study is "found" when its search ended, "screened" when
its batch was screened, "read" when its reading ended. A new table or step in the pipeline needs its rule there.

**The length.** Each part between two stage changes gets at least 3 seconds and a share of the rest by the square root of
its real time, so long stages are shortened more. Waits for the daily limit and pauses are left out.

**Playing.** `Player` writes the rows into a separate `research.sqlite3` as time passes, and the normal pages read it.
Going back builds the earlier state again from the beginning, so whatever round 2 added disappears.

**Safety.** The research worker doesn't start, the API keys are empty, and every change except the demo's own steps is
refused (403). The normal app never loads any of this: it needs `HELIX_DEMO=1`.

**Approximate details.** Values that were saved only once show their last value from the start: an explanation's rating
after round 1, and the wording of a finding before its check. The dates on the Advanced view are the recorded ones.
