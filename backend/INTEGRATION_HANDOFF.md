# markov-notes 1.4.0: frontend integration handoff

For: Codex (frontend and integration). From: Claude Code (backend).
**Frozen:** `markov-notes` **1.4.0** on API **2.0**. The model and the shared contract won't change during integration; a later model version will be announced with a version bump.
**Contract:** [`docs/AI_GENERATION_CONTRACT_V2.md`](../docs/AI_GENERATION_CONTRACT_V2.md) is the source of truth, including decisions D1–D26. This page is a quick-start.
**Checked:** every JSON block below is a real response. `tests/test_integration_handoff.py` replays them against the server, so if this page drifts from the code, the tests fail.

## 1. Server setup and tests

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
```

```bash
uvicorn main:app --port 8001
```

```bash
python -m pytest
```

* **Python:** 3.9 or later. Use the pinned requirements; pydantic is pinned to 2.11.7 for FastAPI 0.115.6.
* **CORS:** allows `http://localhost:8000` and `http://127.0.0.1:8000`.
* **v1 is unchanged:** `POST /generate-pattern` behaves exactly as before, pinned by golden fixtures.
* **Tests:** `python -m pytest` runs all 300+ tests in about 15 s.

## 2. `GET /v2/capabilities`

Build the AI actions from this response; don't hard-code them. Exact response:

<!-- handoff:capabilities response -->
```json
{
  "apiVersion": "2.0",
  "modes": {
    "variation": {"roles": ["drums", "bass", "chords", "lead", "pad", "other"], "preserve": ["none", "pitches", "rhythm", "both"]}
  },
  "ppq": 480,
  "timeSignatures": [[4, 4]],
  "quantizeTicks": [60, 120, 240, 480],
  "limits": {"tracks": 1, "clips": 1, "targetClips": 1, "notesPerClip": 2048, "maxClipLengthTicks": 122880, "maxBodyBytes": 1048576},
  "models": [{"id": "markov-notes", "version": "1.4.0", "family": "markov-chain", "neural": false}]
}
```

## 3. A runnable `POST /v2/generate`

```bash
curl -s -X POST http://127.0.0.1:8001/v2/generate -H 'content-type: application/json' -d @examples/variation_request.json
```

The request is an 8-bar A-minor lead clip at bar 9, with `n1` locked, `amount` 0.5 and seed 42 (`examples/variation_request.json`):

<!-- handoff:generate request -->
```json
{
  "mode": "variation",
  "style": "balanced",
  "bpm": 120,
  "timeSignature": [4, 4],
  "ppq": 480,
  "seed": 42,
  "key": {"tonic": "A", "scale": "minor"},
  "tracks": [{"id": "t1", "name": "Lead", "role": "lead"}],
  "clips": [
    {
      "id": "c1",
      "trackId": "t1",
      "startTick": 15360,
      "lengthTicks": 15360,
      "notes": [
        {"id": "n1", "pitch": 69, "startTick": 0, "durationTicks": 240, "velocity": 96},
        {"id": "n2", "pitch": 72, "startTick": 480, "durationTicks": 240, "velocity": 88},
        {"id": "n3", "pitch": 70, "startTick": 960, "durationTicks": 480, "velocity": 90},
        {"id": "n4", "pitch": 74, "startTick": 1920, "durationTicks": 240, "velocity": 84}
      ]
    }
  ],
  "targetClipIds": ["c1"],
  "options": {
    "amount": 0.5,
    "preserve": "none",
    "locks": [{"clipId": "c1", "noteId": "n1"}],
    "quantizeTicks": 120
  }
}
```

The exact response (`examples/variation_response.json`):

<!-- handoff:generate response -->
```json
{
  "apiVersion": "2.0",
  "mode": "variation",
  "seed": 42,
  "style": "balanced",
  "bpm": 120,
  "model": {"id": "markov-notes", "version": "1.4.0", "family": "markov-chain", "neural": false, "trainedOn": "the target clip's notes plus built-in style priors"},
  "candidates": [
    {
      "candidateId": "cand-eafd1d7950058d63",
      "sourceClipId": "c1",
      "clip": {
        "trackId": "t1",
        "startTick": 15360,
        "lengthTicks": 15360,
        "notes": [
          {"id": "n1", "pitch": 69, "startTick": 0, "durationTicks": 240, "velocity": 96, "origin": "source"},
          {"id": "n2", "pitch": 72, "startTick": 360, "durationTicks": 240, "velocity": 88, "origin": "modified", "changed": ["startTick"]},
          {"id": "n3", "pitch": 69, "startTick": 960, "durationTicks": 480, "velocity": 90, "origin": "modified", "changed": ["pitch"]},
          {"id": "n4", "pitch": 74, "startTick": 1920, "durationTicks": 240, "velocity": 84, "origin": "source"}
        ]
      },
      "removedNotes": [],
      "usedContextClipIds": []
    }
  ],
  "warnings": []
}
```

**Timing:**
* Clip `startTick` is relative to the song: bar *b* starts at `(b − 1) × 1920`.
* Note `startTick` is relative to the clip.
* 480 PPQ and 4/4 only; eight bars = 15 360 ticks.
* Every note must end within its clip.

## 4. Candidate identity

* **What `candidateId` identifies:** a proposal, not a clip. It's a hash of the whole request (with defaults filled in and the seed resolved) plus the model id and version (contract §6.1).
* **Stable:** the same content gives the same id, whatever the order of notes or locks in the request.
* **Changes:** with any change to the notes, options, seed or model version.

The ids for variations of the §3 request:

<!-- handoff:identity -->
```json
{"sameRequest": "cand-eafd1d7950058d63", "notesReversed": "cand-eafd1d7950058d63", "n2VelocityChangedTo89": "cand-73d809671b6bd3bb", "seed43": "cand-97c568c3129bcf36"}
```

**Seed:** always returned in the response. When the request omits it, the server picks one; sending that seed back reproduces the response exactly (parsed JSON; field order isn't guaranteed).

**Candidates are temporary** (contract §11, D20–D22):
* **Preview:** a candidate isn't part of the project, and discarding it needs no undo entry.
* **Accept:** one undoable action that **replaces the selected clip's notes** with `candidate.clip.notes`. The clip keeps its own id, position and length. Never use `candidateId` as a clip id.
* **Stale check:** before accepting, compare a snapshot of everything you sent (clip notes and placement, track role, project key, options) with the current project. If anything differs, discard the candidate or request again.

## 5. Note provenance

Every source note appears **exactly once**: either in `clip.notes`, as `source` (unchanged) or `modified` (with `changed` listing the fields that differ), or in `removedNotes`. `generated` notes have temporary ids `gen-1`, `gen-2`, … numbered in time order.

On accept (D20):
* **`source` and `modified` notes keep their ids.**
* **`gen-N` notes get permanent frontend ids.**

This free-variation request (`amount` 1.0, `n1` locked) produces all four kinds of record:

<!-- handoff:provenance request -->
```json
{
  "mode": "variation",
  "seed": 99,
  "key": {"tonic": "A", "scale": "minor"},
  "tracks": [{"id": "t1", "role": "lead"}],
  "clips": [
    {
      "id": "c1",
      "trackId": "t1",
      "startTick": 0,
      "lengthTicks": 1920,
      "notes": [
        {"id": "n1", "pitch": 69, "startTick": 0, "durationTicks": 240, "velocity": 96},
        {"id": "n2", "pitch": 72, "startTick": 480, "durationTicks": 240, "velocity": 88},
        {"id": "n3", "pitch": 71, "startTick": 960, "durationTicks": 240, "velocity": 90},
        {"id": "n4", "pitch": 74, "startTick": 1440, "durationTicks": 240, "velocity": 84}
      ]
    }
  ],
  "targetClipIds": ["c1"],
  "options": {"amount": 1.0, "preserve": "none", "locks": [{"clipId": "c1", "noteId": "n1"}]}
}
```

<!-- handoff:provenance response -->
```json
{
  "apiVersion": "2.0",
  "mode": "variation",
  "seed": 99,
  "style": "balanced",
  "bpm": 120,
  "model": {"id": "markov-notes", "version": "1.4.0", "family": "markov-chain", "neural": false, "trainedOn": "the target clip's notes plus built-in style priors"},
  "candidates": [
    {
      "candidateId": "cand-570bd6e9881bddaa",
      "sourceClipId": "c1",
      "clip": {
        "trackId": "t1",
        "startTick": 0,
        "lengthTicks": 1920,
        "notes": [
          {"id": "n1", "pitch": 69, "startTick": 0, "durationTicks": 240, "velocity": 96, "origin": "source"},
          {"id": "n3", "pitch": 71, "startTick": 960, "durationTicks": 240, "velocity": 90, "origin": "source"},
          {"id": "gen-1", "pitch": 65, "startTick": 1440, "durationTicks": 240, "velocity": 90, "origin": "generated"},
          {"id": "n4", "pitch": 74, "startTick": 1560, "durationTicks": 240, "velocity": 84, "origin": "modified", "changed": ["startTick"]}
        ]
      },
      "removedNotes": [{"clipId": "c1", "noteId": "n2", "reason": "dropped"}],
      "usedContextClipIds": []
    }
  ],
  "warnings": []
}
```

* **`n1`** is locked, so it's returned as `source`. **`n3`** wasn't chosen for an edit, so it's also `source`.
* **`n4`** is `modified`: it moved one grid step (`changed: ["startTick"]`).
* **`n2`** was dropped, so it's listed in `removedNotes`.
* **`gen-1`** is new.

The edit budget is ⌈1.0 × 3 unlocked⌉ = 3, and all three edits were used.

## 6. Validation errors

Invalid requests get **422** in FastAPI's standard format (D23). Check `status`, and read `detail[].loc` and `detail[].msg`.
* For a rule that spans fields, such as a note past the clip end, `loc` points at the containing object (here, the clip), and `msg` names the note.
* `input` echoes what was sent.

**A note ends past its clip** (`startTick` 1800 + `durationTicks` 240 > 1920):

<!-- handoff:error-past-end request -->
```json
{
  "mode": "variation",
  "seed": 1,
  "tracks": [{"id": "t1", "role": "lead"}],
  "clips": [
    {
      "id": "c1",
      "trackId": "t1",
      "startTick": 0,
      "lengthTicks": 1920,
      "notes": [{"id": "n1", "pitch": 60, "startTick": 1800, "durationTicks": 240, "velocity": 90}]
    }
  ],
  "targetClipIds": ["c1"]
}
```

<!-- handoff:error-past-end response 422 -->
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["body", "clips", 0],
      "msg": "Value error, clip 'c1': note 'n1' ends at tick 2040, past the clip length 1920",
      "input": {
        "id": "c1",
        "trackId": "t1",
        "startTick": 0,
        "lengthTicks": 1920,
        "notes": [{"id": "n1", "pitch": 60, "startTick": 1800, "durationTicks": 240, "velocity": 90}]
      },
      "ctx": {"error": {}}
    }
  ]
}
```

**An unknown field** (fields are camelCase; unknown or snake_case fields are rejected):

<!-- handoff:error-unknown-field request -->
```json
{
  "mode": "variation",
  "seed": 1,
  "tracks": [{"id": "t1", "role": "lead"}],
  "clips": [
    {
      "id": "c1",
      "trackId": "t1",
      "startTick": 0,
      "lengthTicks": 1920,
      "notes": [{"id": "n1", "pitch": 60, "startTick": 0, "durationTicks": 240, "velocity": 90}]
    }
  ],
  "targetClipIds": ["c1"],
  "temperature": 0.7
}
```

<!-- handoff:error-unknown-field response 422 -->
```json
{
  "detail": [
    {"type": "extra_forbidden", "loc": ["body", "temperature"], "msg": "Extra inputs are not permitted", "input": 0.7}
  ]
}
```

**An unsupported mode** (only `variation` exists in 2.0):

<!-- handoff:error-mode request -->
```json
{
  "mode": "continuation",
  "seed": 1,
  "tracks": [{"id": "t1", "role": "lead"}],
  "clips": [
    {
      "id": "c1",
      "trackId": "t1",
      "startTick": 0,
      "lengthTicks": 1920,
      "notes": [{"id": "n1", "pitch": 60, "startTick": 0, "durationTicks": 240, "velocity": 90}]
    }
  ],
  "targetClipIds": ["c1"]
}
```

<!-- handoff:error-mode response 422 -->
```json
{
  "detail": [
    {
      "type": "literal_error",
      "loc": ["body", "mode"],
      "msg": "Input should be 'variation'",
      "input": "continuation",
      "ctx": {"expected": "'variation'"}
    }
  ]
}
```

**Bodies over 1 MiB** with a declared `Content-Length` get **413** before parsing: `{"detail": "request body exceeds 1048576 bytes"}`.

## 7. Current limitations (1.4.0)

* **Scope:**
  * One track, one clip and one candidate per request; `variation` only.
  * No `new` or `continuation`, and no context from other clips.
  * 480 PPQ and 4/4 only.
* **What the model is:** a Markov chain, `neural: false`. It learns only from the target clip plus built-in style priors. It doesn't follow chords or phrase structure, doesn't coordinate tracks, and doesn't produce swing or triplets. Chords are varied note by note, not re-voiced.
* **Rhythm variation** (`preserve: "pitches"`):
  * Shifts go to the nearest position within a beat where the clip already has notes, falling back to ±1 grid step (D25).
  * On lead and bass they never land where another note starts (D26).
* **Fallback stacking:** the ±1-step fallback has no such check, so it can still land a note on another note's start in a lead or bass part. That makes an accidental two-note chord, more often than a random baseline would. Fixture clips average 0.27 new stacked onsets per rhythm variation, against 0.15 for random. This predates 1.4.0, which lowered it, and is a planned 1.5 fix.
* **Tie-break:** when two used positions are equally near, the model favours the clip's most-used one. That slightly over-concentrates notes; on two held-out clip sets it does a little worse than a coin flip. Also a planned 1.5 fix.
* **Free variation** (`preserve: "none"`): shifts are exactly ±1 grid step. Added and shifted notes may overlap notes of *other* pitches, even in lead and bass parts. Only same-pitch overlaps are forbidden. For example, `gen-1` and `n4` in §5 overlap.
* **Sparse clips:** with only a handful of notes, the model has little to learn from, and stepwise motion and durations can end up worse than random.
* **Chunked request bodies** aren't size-checked before parsing; the per-field limits still apply.
* **Measured quality, but no listening tests:** quality has been measured against copy and random baselines on five clip sets (`backend/quality/report*.md`, contract §14) but never checked by ear.
