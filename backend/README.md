# CS Music Platform Backend

FastAPI service for AI-assisted pattern generation. It generates 4-track × 16-step rhythm grids with a **Markov-chain model** (`markov.py`). This is a small statistical model that learns from the grid you send. It is **not a trained neural network**, and it has no training data beyond that grid and a few hand-written style patterns.

## Setup

Requires Python 3.9+.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt   # or requirements.txt to run the server only
```

## Run Locally

```bash
uvicorn main:app --reload --port 8001
```

The frontend calls `http://127.0.0.1:8001/generate-pattern`. CORS allows `http://localhost:8000` and `http://127.0.0.1:8000`.

## Test

From `backend/` with the virtualenv active:

```bash
python -m pytest
```

* `tests/test_markov.py` covers grid validation, learned transition probabilities, generation behaviour, and empty-input fallback.
* `tests/test_api.py` covers the HTTP contract, including `422` responses for invalid grids.
* `tests/test_v1_golden.py` pins `POST /generate-pattern` output: 84 recorded request/response pairs in `tests/fixtures/v1_generate_pattern.json`. They cover every style, grids that are omitted, `null`, empty, sparse, regular, mixed and full, and three seeds with different `bpm` values. Any change to the parsed response content (generated grid, `model` string or echoed fields) fails these tests. Field order is not checked, because it isn't part of the contract.
* `tests/test_v2_generate.py` covers `POST /v2/generate` and `GET /v2/capabilities`: one 422 test per validation rule (each pinned to the field or message it must fail on), valid boundary cases, the response shape, warnings, and candidate-id stability.
* `tests/test_v2_determinism.py` runs 150 varied requests in three separate processes with different `PYTHONHASHSEED` values. It requires identical parsed JSON across all of them and the test process, checks that each process really hashes strings differently, and replays a server-chosen seed in another process. `tests/determinism_worker.py` is the worker script it starts.
* `tests/test_quality_report.py` smoke-tests the quality report script (see [Quality report](#quality-report)).
* `tests/test_docs_examples.py` keeps `examples/`, this README and the contract's JSON examples in sync with the live endpoints.
* `tests/test_variation_properties.py` uses Hypothesis to check 11 contract properties, plus determinism, on 500 generated requests. These cover note accounting, the edit budget, locks, the operations each `preserve` mode allows, operation sizes, the pitch sequence, drum pitches, key and range, and note validity. The budget check uses its own exact oracle: edits must equal ⌈amount × unlocked⌉ unless the shortfall warning reports the gap. The default profile is derandomized, so runs are repeatable. It also doesn't shrink failures: shrinking these requests can take Hypothesis about five minutes, so a failure is reported at once, with the unshrunk example. For a wider random search that does shrink failures, run `HYPOTHESIS_PROFILE=explore python -m pytest tests/test_variation_properties.py` (5,000 random examples, about 80 s while passing).

### Golden-output tests

If a golden test fails, v1 output has changed for clients. When the change is **intended**, re-record the fixtures in the same change and tell the frontend owner:

```bash
python tests/update_v1_golden.py
```

The script lists which cases changed. Cases without a `seed` are not recorded, because their output is random by design.

Use the pinned versions in `requirements.txt` and `requirements-dev.txt`:
* Older FastAPI/Starlette releases are not compatible with `httpx` 0.28, so `TestClient` fails there.
* pydantic is pinned to 2.11.7. With pydantic 2.12 or later, FastAPI 0.115.6 emits `UnsupportedFieldAttributeWarning`s for the camelCase v2 models.

## v2: single-clip variation

`POST /v2/generate` proposes a **variation of one clip**. Within limits the request sets, it moves, resizes, repitches, re-velocities, drops or adds notes, and returns the result as a temporary candidate that the frontend may accept or discard. The full contract is [`docs/AI_GENERATION_CONTRACT_V2.md`](../docs/AI_GENERATION_CONTRACT_V2.md); this section summarizes what is implemented.

### What it does

* **Model:** `markov-notes` 1.4.0 (`variation.py`). It's a Markov-chain model, **not a neural network and not trained on a music corpus**. Everything it learns comes from the target clip's own notes:
  * which grid positions get onsets (the v1 rhythm chain, generalized to any clip length and grid), weighted by how often the clip uses each position in the bar, so added notes follow the clip's rhythm (new in 1.3.0)
  * which pitch intervals occur between consecutive notes, weighted by how often the clip uses each pitch class, so new pitches keep the clip's pitch mix (new in 1.2.0)
  * velocities for each position in the bar and pitch, falling back to coarser groups, so accents and each drum's level are kept (new in 1.1.0)
  * durations at each position within the beat

  It also uses the built-in style patterns as a weak prior.
* **Edit budget:** `options.amount` (0–1) allows ⌈amount × unlocked notes⌉ edits. `amount: 0` returns the clip unchanged.
* **Allowed operations:** `options.preserve` sets them.
  * `none`: everything, including adding and dropping notes.
  * `pitches`: timing, length and velocity only; the pitch order is kept. Since 1.4.0, a timing shift moves a note to the nearest position within a beat where the clip already has notes, falling back to one grid step. On lead and bass it won't land where another note starts (contract D25, D26).
  * `rhythm`: pitch and velocity only.
  * `both`: velocity only.
  * On `drums` tracks, pitches never change.
* **Locks:** `options.locks` pins notes, so they come back unchanged.
* **Key:** `key` limits only the pitches the model chooses. Notes it doesn't repitch keep their original pitch, even when that pitch is outside the key.
* **Timing:** integer ticks at 480 PPQ, 4/4 only. Clip `startTick` is relative to the song, and note `startTick` is relative to the clip. Eight bars = 15,360 ticks. `options.quantizeTicks` is 60, 120 (the default), 240 or 480.

### What it returns

* **One candidate** holding the full proposed clip. The clip has no id.
* **Note origins:** each note is `source` (unchanged), `modified` (with a `changed` list of the fields that differ) or `generated` (with an id `gen-1`, `gen-2`, …). Dropped notes are listed in `removedNotes`. Every source note appears exactly once, either in the clip or in `removedNotes`.
* **Reproducible:** the response includes the `seed` it used. The same request with that seed gives identical parsed JSON, in any process. Tests check this across separate processes with different `PYTHONHASHSEED` values.
* **Warnings:** non-blocking `warnings` cover cases like a fully locked or empty clip, `key` on a drums track, or edits the clip had no room for. Contract §5.2 lists them all.
* **Errors:** invalid requests get standard FastAPI 422 errors. Bodies over 1 MiB with a declared length get 413.

### How the frontend uses it (contract decisions D19–D24)

* **Request:** sends the selected clip, its track's role (unknown roles become `other`) and the project key.
* **Preview:** shows the candidate as a temporary preview. The project doesn't change, and discarding the candidate needs no undo entry.
* **Stale check:** before accepting, compares a snapshot of every input it sent with the current project, and discards the candidate if anything changed.
* **Accept:** **replaces the selected clip's notes** in one undoable action. `source` and `modified` notes keep their ids; `generated` notes get permanent frontend ids.
* **Capabilities:** reads `GET /v2/capabilities` to offer only the modes, roles and preserve options the server supports.

### Runnable example

Start the server (see [Run Locally](#run-locally)), then from `backend/`:

```bash
curl -s -X POST http://127.0.0.1:8001/v2/generate -H 'content-type: application/json' -d @examples/variation_request.json
```

The request is the contract's §4 example: an 8-bar A-minor lead clip starting at bar 9, with `n1` locked, `amount` 0.5 and seed 42. The response is exactly `examples/variation_response.json`:
* `n2` moved one sixteenth earlier.
* The out-of-key B♭ (`n3`) was repitched to A, a pitch class the clip already uses.
* `n1` and `n4` are unchanged.

To list what the server supports:

```bash
curl -s http://127.0.0.1:8001/v2/capabilities
```

`tests/test_docs_examples.py` checks that the example files, this README's commands, and the contract's §4, §5 and §5.1 JSON match the live endpoints.

### Quality report

```bash
python quality_report.py                 # markdown on stdout, about 5 s
python quality_report.py --out quality/report.md --json quality/report.json
```

`quality_report.py` compares `markov-notes` with two baselines on the five hand-written clips in `quality/clips.json`:
* **copy:** the source unchanged.
* **random:** the same engine with every learned choice made uniform. It makes the same number and kinds of edits under the same rules.

`--clips` runs the same report on another clip file:
* `quality/holdout_clips.json`: three clips not used to tune the model.
* `quality/holdout_clips_2.json`: four melodic clips written before 1.2.0 and not run until its design was fixed.
* `quality/holdout_clips_3.json`: five rhythm-focused clips written before 1.3.0 and not run until its design was fixed.
* `quality/holdout_clips_4.json`: five clips (house, dembow, eighth-note lead, swung comping, pop bass) written before 1.4.0 and not run until its design was fixed.

 Results are paired by seed. A "yes" or "no" verdict needs a 95% interval that excludes zero. The current (1.4.0) results are in `quality/report.md` and `quality/report-holdout.md`, `-2.md`, `-3.md` and `-4.md`, and earlier versions are archived in `quality/archive/`. The contract covers the 1.0.0 findings in §14.1, the proposed thresholds in §14.2, the 1.1.0 accent fix in §14.3, the 1.2.0 pitch-class fix in §14.4, the 1.3.0 onset change in §14.5, and the 1.4.0 rhythm-variation shifts in §14.6. `tests/test_quality_report.py` checks that the script runs and that its baselines are what they claim to be, and two regression guards:
* velocity edits keep accents on four accented clips, two of them held-out (these fail on the 1.0.0 velocity rule);
* repitches keep the clip's pitch-class mix on three clips (these fail on the 1.1.0 pitch rule);
* added notes follow the clip's rhythm on two clips (these fail on the 1.2.0 onset rule);
* rhythm-variation shifts land closer to the clip's rhythm than with D25 switched off, on two clips.

`tests/test_shift_rule.py` pins down the D25 shift rule with exact scenarios: nearest position, ties, fallback, the single-line skip, drum stacking, and free variation unchanged.

### v2 limitations

* **One clip at a time.** Exactly one track, one clip and one candidate per request. No `new` or `continuation` modes, and no context from other clips.
* **No musical structure.** It doesn't follow chords or phrase structure, doesn't coordinate with other tracks, and doesn't produce swing or triplets.
* **Simple pitch model.** It's a count of intervals between consecutive notes. Polyphonic clips (chords, pads) are varied note by note, not re-voiced.
* **Only learns from the clip.** With very few notes there's little to learn, so choices lean on the style prior and on random sampling.
* **Speed.** A typical 4-bar clip takes about 0.5 ms. The worst case allowed, 2048 notes with `amount: 1` and `preserve: "none"`, takes about 0.8 s.
* **Chunked bodies.** Bodies sent without a declared length aren't size-checked before parsing; the per-field limits still apply.
* **Partial advantage over random.** Measured against a random baseline (see [Quality report](#quality-report)):
  * **Better:** velocities, including keeping accents; the clip's pitch-class mix (since 1.2.0); where added notes land (since 1.3.0); and the melodic shape of the line (stepwise motion and pitch range).
  * **Onsets in rhythm variation:** since 1.4.0 they land 9–25% closer to the source, because shifts go to positions the clip uses. The model's own choices add nothing on top of that rule, and are slightly worse than random on two held-out sets.
  * **Stacked notes in lead and bass:** in rhythm variation, the one-step fallback shift sometimes lands a note where another starts, more often than random would. This predates 1.4.0, and 1.4.0 reduces it.
  * **Worse on very sparse clips:** with only a handful of notes (for example a 6-note bass), there's too little to learn, and stepwise motion and durations can end up worse than random.
* **No listening tests.** None of this has been checked by ear.

## Endpoints

### `GET /health`

Returns `{"status": "ok"}`.

### `POST /generate-pattern`

Request:

```json
{
  "style": "balanced",
  "bpm": 120,
  "grid": [[1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0], "...3 more tracks"],
  "seed": 42
}
```

| Field   | Required | Notes |
|---------|----------|-------|
| `style` | no (default `balanced`) | One of `balanced`, `melodic`, `beat`, `ambient`. |
| `bpm`   | no (default `120`) | 40–240. Passed through unchanged; it does not affect generation. |
| `grid`  | no | Exactly 4 tracks × 16 steps. Each value must be the integer `0` or `1` (no `true`/`false`, `1.0`, or `"1"`). Anything else returns `422`. |
| `seed`  | no | Optional integer that makes the output reproducible. The frontend does not need to send it. |

Response:

```json
{ "style": "balanced", "bpm": 120, "grid": [[...16 steps...], "...x4"], "model": "markov-chain-v1" }
```

`model` is `markov-chain-v1` when the model learned from your grid, or `markov-chain-v1/style-seed` when the grid was missing or all zeros.

## How the v1 Model Works

Each track is modelled separately:

1. **State and context.** For every step, the model records whether it is on or off, given (a) whether the previous step was on and (b) the step's position within its beat (`step % 4`). That gives 8 contexts per track. The loop wraps around, so step 15 leads into step 0.
2. **Learning.** It counts on/off outcomes per context from the supplied grid. It then adds the style's seed pattern at half weight as a prior, plus one pseudo-count split by the track's overall hit rate. Contexts with little evidence therefore fall back to "about as busy as this track already is" instead of 50/50.
3. **Sampling.** A new 16-step row is sampled step by step from those probabilities. If a track had hits in the input but the sample came out silent, the model adds one hit at the step it rates most likely.
4. **Empty input.** A missing or all-zero grid has nothing to learn from, so the model trains on the selected style's seed pattern. The result is a varied pattern in that style's character rather than a copy of the seed.

## v1 Limitations

* **Not a neural network, and not trained on a corpus.** It learns only from a single 4×16 grid, which is 16 observations per track, plus a hand-written style prior. It cannot learn genre conventions it has not been shown.
* **Short memory.** It is first-order: each step depends only on the previous step and its beat position. It does not capture phrase structure, call-and-response, or anything longer than one step.
* **Tracks are independent.** It does not model how tracks relate, for example bass locking to kick or a lead avoiding a pad.
* **Rhythm only.** It decides on/off per step. It does not generate pitch, velocity, note length, or swing, and `bpm` is not used.
* **Fixed grid size.** Only 4 tracks × 16 steps are supported. Other sizes are rejected rather than resampled.
* **Variation, not continuation.** It produces a new loop with similar statistics, not "the next bar" after the input.

The `/generate-pattern` contract is designed so this module can later be swapped for a longer-memory or MIDI-trained model without frontend changes.
