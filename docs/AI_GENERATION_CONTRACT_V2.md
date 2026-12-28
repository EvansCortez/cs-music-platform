# AI Generation Contract v2 (Draft, revision 5)

**Status:** Agreed contract (decisions D1–D26 below; no open questions). **All six steps of the implementation plan (§16) are implemented but not committed**: `POST /v2/generate` performs single-clip variation with `markov-notes` 1.4.0, `GET /v2/capabilities` is live, cross-process determinism is tested, `backend/README.md` documents the endpoint with a runnable example, and the quality reports are in (§14.1 for 1.0.0, §14.3 for 1.1.0, §14.4 for 1.2.0, §14.5 for 1.3.0, §14.6 for 1.4.0). The quality thresholds in §14.2 are proposed and not yet agreed.
**Scope of v2.0:** single-clip **variation** through `POST /v2/generate`.

**Ownership:**

| Area | Owner |
|---|---|
| Python backend, generation models, request validation, backend tests | Claude Code |
| Frontend, project data model, playback, editing, undo/redo, MIDI export, integration | Codex |
| This contract | Shared. Changes are proposed and agreed before anyone implements them. |

### Agreed decisions

These came out of the review of revision 3 and are treated as settled. Where the document points to a section, that section is the detailed definition.

| # | Decision | Section |
|---|---|---|
| D1 | Integer ticks at 480 PPQ. 4/4 only at first. | §2 |
| D2 | Separate endpoint `POST /v2/generate`. The v1 implementation stays unchanged. | §1, §12 |
| D3 | v2.0 is single-clip variation only. | §1 |
| D4 | Responses contain a full proposed clip. | §5 |
| D5 | Locked notes are referenced by both `clipId` and `noteId`. | §4 |
| D6 | `amount`, `preserve` and `locks` apply only to variation. | §4 |
| D7 | Each `preserve` mode defines exactly which operations are allowed. | §7.2 |
| D8 | Locked or pitch-preserved notes keep their original pitch, even if it is outside the requested key. | §7.3 |
| D9 | Source notes and generated notes must end within their clip. | §3 |
| D10 | Candidate ids, generated-note ids and removed-note records are deterministic. | §6 |
| D11 | The frontend assigns permanent ids when it accepts a candidate. | §6.4, §11 |
| D12 | Allowed quantize values and input/output limits are specified. | §2, §8 |
| D13 | Determinism means identical **parsed JSON content**. Field order is not a compatibility requirement unless a client demonstrably depends on it. | §10 |
| D14 | Independence between targets holds only when a changed clip is outside the other target's generation context. | §10.2 |
| D15 | v1 golden tests compare parsed JSON content only, with no field-order assertion. The fixtures stay unchanged. (Was U1.) | §12 |
| D16 | Edit budget E = ⌈amount × U⌉; modified, removed and generated notes each use 1. (Was U2.) | §7.1 |
| D17 | `GET /v2/capabilities` ships with v2.0, once variation works (step 3), so the UI only offers working actions. (Was U7.) | §5.1 |
| D18 | Velocity changes of ±1–16, and shifts of exactly one quantize step. (Was U8.) **Amended by D25 for rhythm variation.** | §7.2 |
| D19 | `key` comes from the project settings and is sent with each request. The backend does not detect keys. (Was U3.) | §4, §11 |
| D20 | When a candidate is accepted, `source` and `modified` notes keep their ids, and `generated` notes get permanent ids from the frontend. (Was U4.) | §6.4 |
| D21 | Accepting replaces the selected clip's notes, as one undoable action. (Was U5.) | §11 |
| D22 | Before accepting, the frontend checks a snapshot of every input that produced the candidate. (Was U6.) | §11 |
| D23 | Standard FastAPI 422 validation errors are enough for now; no custom error codes. (Was U9.) | §9 |
| D24 | Frontend track roles are `drums`, `bass`, `chords`, `lead`, `pad` and `other`; the frontend maps any unknown role to `other`. (Was U10.) | §3, §11 |
| D25 | In rhythm variation (`preserve: "pitches"`), a shift moves a note to the **nearest position the clip already uses, within one beat**. If none is valid, it falls back to ±1 grid step. Free variation keeps D18's ±1 step. (Was U11; approved.) Implemented with the single-line refinement in D26. | §7.2, §14.6 |
| D26 | Refinement of D25: on `lead` and `bass` tracks, a rhythm-variation shift may not land on a start another note already has, so single-line parts don't get accidental chords. The ±1-step fallback is unchanged. (Was U12; confirmed.) | §7.2, §14.6 |

### Revision history

| Rev | Change |
|---|---|
| 1 | First draft: `/v2/generate` with clips and the modes `variation`, `continuation` and `new`. |
| 2 | A phrase-based alternative. Withdrawn. |
| 3 | Applied the first review: locks scoped to clips, variation-only options, the preserve table, key rules, candidate ids, removed-note records, the scope set to single-clip variation. |
| 4 | Recorded decisions D1–D14.<br>• Candidates now carry a full `clip` object.<br>• `candidateId` hashes the entire resolved request, so different notes can no longer produce the same id, and is 16 hex characters long.<br>• Each operation is defined precisely, and a modified note counts once against the budget.<br>• Separate input and output limits.<br>• Determinism is defined as parsed JSON content.<br>• Independence is reworded around generation context.<br>• New §11 on how the API maps to the frontend model.<br>• `new` and `continuation` moved out of the v2.0 contract.<br>• New unresolved decisions (§15) and an implementation plan with acceptance criteria (§16). |
| 13 | U12 confirmed as decision D26; no open questions remain. No code change. |
| 12 | `markov-notes` 1.4.0 implements D25 (U11 approved) with a single-line refinement (U12), adds the new-stacked-onsets metric, and adds held-out set 4 (§7.2, §14.6). |
| 11 | `markov-notes` 1.3.0 places added notes on the clip's own rhythm positions (§13, §14.5). Rhythm-variation timing is limited by D18, raised as U11. New held-out set 3. |
| 10 | `markov-notes` 1.2.0 keeps the clip's pitch-class mix (§13, §14.4): before/after on the fixture clips and two held-out sets, examples regenerated, reports archived. |
| 9 | `markov-notes` 1.1.0 keeps accents (§13, §14.3): before/after results, held-out check, examples regenerated. |
| 8 | First quality report: results (§14.1) and proposed thresholds (§14.2). |
| 7 | Records D19–D24 (frontend decisions); no unresolved decisions remain. Status update for steps 4 and 5. |
| 6 | Status update for steps 2 and 3. The order of `removedNotes` and the full list of warnings are now defined (§6.3, §5.2). No contract changes. |
| 5 | Records D15–D18 (U1, U2, U7, U8 agreed).<br>• `GET /v2/capabilities` defined (§5.1).<br>• Body limit stated exactly as 1 MiB, with when 413 applies.<br>• §12 updated for the removed field-order assertion.<br>• Step 1 status recorded in §16. |

---

## 1. Scope

| In v2.0 | Not in v2.0 (returns 422 or isn't offered) |
|---|---|
| `POST /v2/generate` with `mode: "variation"` | `mode: "new"` and `mode: "continuation"`. Planned, but they need their own revision before any implementation. |
| Exactly one target clip, on exactly one track | Several targets; context clips from other tracks |
| One candidate per request | Several candidates per request |
| Time signature 4/4, 480 PPQ | Other meters or resolutions |

`POST /generate-pattern` (v1) is a separate endpoint with its own implementation (`backend/markov.py`). v2 doesn't call it, wrap it or change it.

## 2. Units

| Concept | Value |
|---|---|
| Resolution | **480 ticks per quarter note**, fixed. `ppq` in a request must be `480` if present. |
| Meter | **4/4**, fixed. `timeSignature` must be `[4, 4]` if present. |
| One sixteenth note | 120 ticks |
| One beat (quarter note) | 480 ticks |
| One bar | 1 920 ticks |
| Eight bars | **15 360 ticks** |
| Maximum clip length | 64 bars = 122 880 ticks |
| Pitch | MIDI note number, 0–127 (60 = C4) |
| Velocity | 1–127. Silence is a missing note, never velocity 0. |
| Quantize | `options.quantizeTicks` is one of **60** (1/32), **120** (1/16, the default), **240** (1/8) or **480** (1/4). No triplet grids. |

## 3. Data types

### Note

```json
{ "id": "n1", "pitch": 69, "startTick": 0, "durationTicks": 240, "velocity": 96 }
```

| Field | Type | Rules |
|---|---|---|
| `id` | string | 1–64 characters, unique within its clip. Must not start with `gen-`, which is reserved for generated notes (§6.2). |
| `pitch` | int | 0–127. |
| `startTick` | int | ≥ 0, **relative to the start of its clip**. |
| `durationTicks` | int | > 0. |
| `velocity` | int | 1–127. |

**Rules that apply to every note in a request or a response:**
* **Must end within its clip:** `startTick + durationTicks ≤ clip.lengthTicks`. A source note that breaks this rule returns 422. The backend never produces a note that breaks it, and never clips, wraps or drops a note to make it fit.
* **No same-pitch overlap:** two notes in one clip with the same `pitch` may not overlap in time. Notes of different pitches may overlap (chords, pads).

### Clip

```json
{ "id": "c1", "trackId": "t1", "startTick": 15360, "lengthTicks": 15360, "notes": [] }
```

| Field | Type | Rules |
|---|---|---|
| `id` | string | 1–64 characters. The frontend's own clip id. |
| `trackId` | string | Must match the track in `tracks`. |
| `startTick` | int | ≥ 0, **relative to the start of the song**. |
| `lengthTicks` | int | 1 to 122 880. |
| `notes` | Note[] | 0–2048 notes. Their order in the request has no effect on the result. |

### Track

```json
{ "id": "t1", "name": "Lead", "role": "lead" }
```

| Field | Type | Rules |
|---|---|---|
| `id` | string | 1–64 characters. |
| `name` | string | Optional, at most 64 characters; for display only. |
| `role` | enum | `drums`, `bass`, `chords`, `lead`, `pad` or `other`. On `drums`, pitch identifies the instrument, so pitches are **never changed** and `key` is ignored. |

## 4. Request: `POST /v2/generate`

The example is an 8-bar clip that starts at bar 9.

```json
{
  "mode": "variation",
  "style": "balanced",
  "bpm": 120,
  "timeSignature": [4, 4],
  "ppq": 480,
  "seed": 42,
  "key": { "tonic": "A", "scale": "minor" },
  "tracks": [ { "id": "t1", "name": "Lead", "role": "lead" } ],
  "clips": [
    {
      "id": "c1", "trackId": "t1", "startTick": 15360, "lengthTicks": 15360,
      "notes": [
        { "id": "n1", "pitch": 69, "startTick": 0,    "durationTicks": 240, "velocity": 96 },
        { "id": "n2", "pitch": 72, "startTick": 480,  "durationTicks": 240, "velocity": 88 },
        { "id": "n3", "pitch": 70, "startTick": 960,  "durationTicks": 480, "velocity": 90 },
        { "id": "n4", "pitch": 74, "startTick": 1920, "durationTicks": 240, "velocity": 84 }
      ]
    }
  ],
  "targetClipIds": ["c1"],
  "options": {
    "amount": 0.5,
    "preserve": "none",
    "locks": [ { "clipId": "c1", "noteId": "n1" } ],
    "quantizeTicks": 120
  }
}
```

(`n3`, pitch 70 = B♭, is deliberately outside A minor; see §7.3.)

| Field | Required | Default | Rules |
|---|---|---|---|
| `mode` | yes | — | `"variation"`. Any other value returns 422. |
| `style` | no | `"balanced"` | `balanced`, `melodic`, `beat` or `ambient`. Chooses the built-in style prior. |
| `bpm` | no | `120` | 40–240. Echoed back; not used by the model. |
| `timeSignature` | no | `[4, 4]` | Only `[4, 4]`. |
| `ppq` | no | `480` | Only `480`. |
| `seed` | no | server chooses | An integer from 0 to 4 294 967 295. The seed used is always returned. |
| `key` | no | none | `tonic` is one of `C, C#, D, D#, E, F, F#, G, G#, A, A#, B`; `scale` is `major` or `minor`. The frontend sends the project's key setting (D19). Constrains only pitches the backend chooses (§7.3). |
| `tracks` | yes | — | Exactly 1 track in v2.0: the target clip's track. |
| `clips` | yes | — | Exactly 1 clip in v2.0: the target. |
| `targetClipIds` | yes | — | Exactly 1 id, equal to `clips[0].id`. |
| `options.quantizeTicks` | no | `120` | 60, 120, 240 or 480. |
| `options.amount` | no | `0.3` | **Variation only.** 0.0–1.0. Sets the edit budget (§7.1). |
| `options.preserve` | no | `"none"` | **Variation only.** `none`, `pitches`, `rhythm` or `both` (§7.2). |
| `options.locks` | no | `[]` | **Variation only.** A list of `{ "clipId", "noteId" }` pairs. `clipId` must be a target clip, and `noteId` must be a note in that clip. A duplicate pair or a missing note returns 422. |
| other fields | — | — | Unknown top-level or `options` fields return 422, so a typo can't be silently ignored. |

"Variation only" means that once other modes exist, sending these fields with them will return 422.

## 5. Response (`200 OK`)

The actual `markov-notes` 1.4.0 response to the example above. A test sends the same request, so this output can be reproduced exactly. `n1` is locked, so 3 notes are unlocked; with `amount` 0.5 the edit budget is ⌈0.5 × 3⌉ = 2. This candidate uses both edits:
* `n2` moved one sixteenth earlier.
* The out-of-key `n3` (B♭) was repitched to A. A *chosen* pitch must be in key (§7.3), and since 1.2.0 the model prefers pitch classes the clip already uses (`n1` is an A).

```json
{
  "apiVersion": "2.0",
  "mode": "variation",
  "seed": 42,
  "style": "balanced",
  "bpm": 120,
  "model": {
    "id": "markov-notes",
    "version": "1.4.0",
    "family": "markov-chain",
    "neural": false,
    "trainedOn": "the target clip's notes plus built-in style priors"
  },
  "candidates": [
    {
      "candidateId": "cand-eafd1d7950058d63",
      "sourceClipId": "c1",
      "clip": {
        "trackId": "t1",
        "startTick": 15360,
        "lengthTicks": 15360,
        "notes": [
          { "id": "n1", "pitch": 69, "startTick": 0,   "durationTicks": 240, "velocity": 96, "origin": "source" },
          { "id": "n2", "pitch": 72, "startTick": 360, "durationTicks": 240, "velocity": 88, "origin": "modified", "changed": ["startTick"] },
          { "id": "n3", "pitch": 69, "startTick": 960, "durationTicks": 480, "velocity": 90, "origin": "modified", "changed": ["pitch"] },
          { "id": "n4", "pitch": 74, "startTick": 1920, "durationTicks": 240, "velocity": 84, "origin": "source" }
        ]
      },
      "removedNotes": [],
      "usedContextClipIds": []
    }
  ],
  "warnings": []
}
```

| Field | Meaning |
|---|---|
| `apiVersion` | `"2.0"`. |
| `seed` | The seed actually used. |
| `model` | `family` and `neural` must describe the real model. For every model planned here, that's `"markov-chain"` and `false`. Any change to output for a given seed bumps at least the minor `version`. |
| `candidates` | Exactly 1 in v2.0. |
| `candidates[].clip` | **The full proposed clip**: track, song-relative position, length, and every note it would contain. It deliberately has **no `id`**; the frontend assigns one on acceptance (§6.4). In variation, `trackId`, `startTick` and `lengthTicks` equal the source clip's. |
| `clip.notes` | Sorted by `(startTick, pitch, id)`. Each note has `origin`, and modified notes also have `changed` (§6.3). |
| `removedNotes` | Source notes that aren't in the candidate (§6.3). |
| `usedContextClipIds` | Non-target clips the model read. Always `[]` in v2.0 (§10.2). |
| `warnings` | Strings that don't block the request, for example `"nothing to vary: all notes locked"`. |

Validation errors return **422** in FastAPI's `{"detail": [...]}` format, the same as v1.

### 5.1 `GET /v2/capabilities`

**Live since step 3 (D17).** Its response describes only what the running server actually does, and it is built from the same constants the validation uses:

```json
{
  "apiVersion": "2.0",
  "modes": {
    "variation": {
      "roles": ["drums", "bass", "chords", "lead", "pad", "other"],
      "preserve": ["none", "pitches", "rhythm", "both"]
    }
  },
  "ppq": 480,
  "timeSignatures": [[4, 4]],
  "quantizeTicks": [60, 120, 240, 480],
  "limits": { "tracks": 1, "clips": 1, "targetClips": 1, "notesPerClip": 2048, "maxClipLengthTicks": 122880, "maxBodyBytes": 1048576 },
  "models": [ { "id": "markov-notes", "version": "1.4.0", "family": "markov-chain", "neural": false } ]
}
```

The frontend builds its AI actions from `modes`. A mode or role that isn't listed must not appear as an active control.

### 5.2 Warnings

`markov-notes` 1.4.0 can return these warnings. None of them blocks the request.

| Warning | When |
|---|---|
| `nothing to vary: the clip has no notes` | The target clip is empty. |
| `nothing to vary: every note is locked` | Every note in the clip is locked. |
| `key is ignored on drums tracks` | `key` was sent for a `drums` track. |
| `preserve 'rhythm' on a drums track allows velocity changes only` | §7.2, rule 3. |
| `applied N of E budgeted edits; the rest were blocked by the clip's constraints` | Fewer than E edits fitted, for example in a crowded or very short clip (§7.2, rule 4). |

## 6. Ids and provenance

### 6.1 Candidate id

```
candidateId = "cand-" + first 16 hex characters of SHA-256( canonical(resolvedRequest) + "|" + model.id + "|" + model.version )
```

* `resolvedRequest` is the parsed request with every default filled in and `seed` set to the seed actually used.
* `canonical` sorts each clip's notes by `(startTick, pitch, id)` and the locks by `(clipId, noteId)`, then serializes as JSON with sorted keys and no whitespace (`separators=(",", ":")`), UTF-8.
* Identical request content therefore always gives the same `candidateId`, whatever the field order or note order in the request. Any difference in notes, options, seed or model version gives a different id, apart from SHA-256 collisions (about 1 in 2⁶⁴).
* A `candidateId` identifies a proposal. **It is never a clip id.**

### 6.2 Generated-note ids

New notes get `gen-1`, `gen-2`, … numbered in `(startTick, pitch)` order within the candidate. They're deterministic, unique within the candidate, and can't collide with source ids, because source ids may not start with `gen-`. They mean nothing outside the candidate.

### 6.3 Note origins and removed notes

| `origin` | Meaning |
|---|---|
| `source` | A source note returned with every field identical. |
| `modified` | A source note with the same `id` in which at least one field differs. `changed` lists which of `pitch`, `startTick`, `durationTicks` and `velocity` changed, in that order. |
| `generated` | A new note with a `gen-` id. |

`removedNotes` holds one `{ "clipId", "noteId", "reason" }` per source note left out of the candidate, in source order, i.e. sorted by `(startTick, pitch, id)`. In v2.0 `reason` is always `"dropped"`.

**Accounting rule:** every note id in the source clip appears **exactly once**, either in `clip.notes` (as `source` or `modified`) or in `removedNotes`. Every other note in `clip.notes` is `generated`.

### 6.4 Permanent ids are the frontend's

The backend issues only `candidateId` and `gen-N` ids. When the user accepts a candidate, the frontend:
* assigns the accepted clip's permanent id, whether it replaces the source clip's contents or becomes a new clip (§11)
* assigns permanent ids to `gen-N` notes
* keeps the ids of `source` and `modified` notes (D20)

The backend never keeps ids or candidates between requests; it holds no state.

## 7. Variation rules

### 7.1 Edit budget

* Let **U** be the number of unlocked notes in the target clip. The edit budget is **E = ⌈amount × U⌉**.
* Each **modified** note, each **removed** note and each **generated** note uses **1** from the budget, so `modified + removed + generated ≤ E`.
* A note that receives several operations (for example a shift and a velocity change) is still one modified note and uses 1.
* `amount = 0` gives E = 0: the candidate's notes equal the source exactly, all with origin `source`.
* `U = 0` (every note locked, or an empty clip) gives the source back unchanged, with a warning.

### 7.2 Operations, and what each `preserve` mode allows

| Operation | Precise definition |
|---|---|
| **keep** | Return the note unchanged (`source`). |
| **drop** | Leave the note out and list it in `removedNotes`. |
| **add** | Create a `generated` note. Its `startTick` is a multiple of `quantizeTicks`, its `durationTicks` a positive multiple of `quantizeTicks`, and its velocity is taken from the clip's own velocities at the same beat position. Its pitch follows the add rule below. |
| **shift** | **Free variation** (`preserve: "none"`): change `startTick` by exactly **+`quantizeTicks` or −`quantizeTicks`** from its **original** value; a note that was off the grid stays the same distance off the grid. **Rhythm variation** (`preserve: "pitches"`, D25): move to the nearest start within one beat (480 ticks) whose position in the bar is one where the clip's source notes start, with ties broken by the onset weight. A candidate must pass every other rule (inside the clip, no same-pitch overlap, pitch order kept). On `lead` and `bass` tracks it also mustn't be a start another note already has (D26). If no candidate is valid, shift by ±`quantizeTicks` as in free variation. `durationTicks` is unchanged in both cases. |
| **resize** | Set `durationTicks` to a positive multiple of `quantizeTicks`. `startTick` is unchanged. |
| **revelocity** | Change `velocity` by a non-zero amount between −16 and +16, then clamp to 1–127. If clamping leaves the velocity unchanged, the operation isn't applied. |
| **repitch** | Set a new `pitch` chosen under §7.3. Never on `drums`. |

| `preserve` | Note count | keep | drop | add | shift | resize | revelocity | repitch |
|---|---|---|---|---|---|---|---|---|
| `none` | may change | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ (not `drums`) |
| `pitches` (rhythm variation) | **unchanged** | ✅ | ❌ | ❌ | ✅ | ✅ | ✅ | ❌ |
| `rhythm` (melodic variation) | **unchanged** | ✅ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ (not `drums`) |
| `both` (dynamics only) | **unchanged** | ✅ | ❌ | ❌ | ❌ | ❌ | ✅ | ❌ |

**Rules on top of the table:**
1. **Locked notes** only ever get **keep**. They are returned as `source` and don't use budget.
2. **`pitches` keeps the pitch sequence.** Sort the source notes by `(startTick, pitch)` and list their pitches. The candidate must give the same list in the same order, so a shift that would reorder notes isn't applied.
3. **`rhythm` on `drums`** behaves like `both`, and the response includes a warning saying so.
4. **The rules in §3 still apply.** Notes must end within the clip, there may be no same-pitch overlap, and the note limits in §8 hold. An operation whose result would break any of these isn't applied. Its budget is not spent, and the backend may try another operation instead.
5. **Pitch for an added note** under `preserve: "none"`, on a melodic track: chosen as in §7.3. On `drums`: one of the pitches already in the clip.
6. **No random rewrites:** the backend never applies an operation that isn't allowed for the request's `preserve` mode, and never changes a field that isn't listed in `changed`.

### 7.3 Key and original pitches

* **Original pitches are kept.** A note keeps its source pitch, even outside `key`, whenever it is locked, the `preserve` mode doesn't allow repitch (`pitches` or `both`), or it simply wasn't chosen for repitch. The backend never "corrects" a note into key unless it was going to repitch it anyway.
* **Chosen pitches** (from **repitch**, or for a melodic **add**) must be:
  * in `key` when a key is given, or otherwise among the pitch classes already in the clip;
  * within the clip's existing pitch range ±5 semitones, and 0–127.
* If there's no key and the clip has no notes, nothing needs a chosen pitch, because U = 0.
* In the §5 example, `n3` (B♭, outside A minor) was chosen for repitch, so its new pitch had to be in key (it became A). Had it been left alone, locked, or under `pitches` or `both`, it would have stayed B♭; tests check all three of those cases.

## 8. Limits

| Input limit (v2.0) | Value | Over the limit |
|---|---|---|
| Request body | 1 MiB (1 048 576 bytes) | 413 (see §9) |
| `tracks` | exactly 1 | 422 |
| `clips` | exactly 1 | 422 |
| `targetClipIds` | exactly 1 | 422 |
| Notes per clip | 0–2048 | 422 |
| `clip.lengthTicks` | 1–122 880 (64 bars) | 422 |
| `clip.startTick` | 0 – 2 147 483 647 | 422 |
| `options.locks` | at most the number of notes in the clip | 422 |
| Id and name strings | 1–64 characters | 422 |

| Output guarantee (v2.0) | Value |
|---|---|
| Candidates per response | exactly 1 |
| Notes in `candidate.clip.notes` | at most 2048. Adds that would exceed this aren't applied. |
| Generated notes | at most E |
| `removedNotes` | at most E, and only under `preserve: "none"` |
| Every note | ends within the clip, with no same-pitch overlaps (§3) |
| Response size | below 1 MiB at these limits |

## 9. Errors

| Situation | Status |
|---|---|
| Any rule in §2–§8 broken, unknown field, unsupported mode, `gen-` prefix on a source id | 422, standard FastAPI `{"detail": [...]}` (D23) |
| Body over 1 MiB with a declared `Content-Length` | 413, before the body is parsed |
| Body without a declared length (chunked) | Not size-checked before parsing in v2.0; the per-field limits in §8 still apply, with 422 |
| Unexpected server error | 500. No partial candidate is ever returned. |

## 10. Determinism and independence

### 10.1 Determinism

* **Definition:** two responses are identical when their **parsed JSON content** is equal.
* **Not part of the guarantee:** field order and whitespace. They are not compatibility requirements unless a client demonstrably depends on them. No current client does: `app.js` reads the v1 response by field name (`data.grid`, `data.style`, `data.model`).
* **Guarantee:** requests with the same parsed content (after the canonicalization in §6.1, so note and lock order don't matter), with the same `seed` and served by the same `model.id` and `model.version`, return identical parsed JSON. This holds across processes, restarts and `PYTHONHASHSEED` values.
* **How:** each request uses its own random generator, seeded from `seed`. Any extra random streams are derived with SHA-256, never Python's `hash()`.
* **No seed sent:** the server picks one and returns it, and sending it back reproduces the response.

### 10.2 Independence

* **What a candidate depends on:** for target **T**, only the request's common fields and options, the model, T's track and notes, and the clips in its `usedContextClipIds`. Together these are T's **generation context**.
* **Independence holds** for a changed clip X when X is **outside** T's generation context. Then changing X can't change T's candidate.
* **No independence otherwise.** If X is in T's context, T's candidate can change, and if two targets are in each other's context, each can change the other's.
* **In v2.0** the context is only the target clip itself (`usedContextClipIds` is always `[]`), so a candidate depends on nothing outside its own clip. That also holds for clips that exist in the project but aren't sent.

## 11. How the API maps to the frontend model

This is the backend's understanding of the proposed frontend model. Codex owns the model, and anything here that doesn't match it is a contract question, not a frontend bug.

| Frontend concept | API representation |
|---|---|
| Project timing at 480 PPQ | All tick values are 480 PPQ; `ppq` is fixed at 480. |
| Clip placed on the song timeline | `clip.startTick`, relative to the song: bar *b* (counting from 1) starts at `(b − 1) × 1920`. |
| Clip length | `clip.lengthTicks`. Eight bars of 4/4 = 15 360. |
| Note inside a clip | `note.startTick`, relative to the clip. A note on beat 2 of the clip's first bar has `startTick` 480, wherever the clip sits in the song. |
| Song position of a note | `clip.startTick + note.startTick`. The frontend computes it; the API never sends it. |
| Track | `{ id, name, role }`. Only `role` affects generation. Frontend roles map one-to-one; any unknown role is sent as `other` (D24). |
| Project key | Sent as `key` with each request (D19). |

### Candidate lifecycle

1. **Request.** The frontend serializes the selected clip and its track into a request. The project is not changed.
2. **Temporary candidate.** The response's candidate stays a **temporary proposal**: the frontend holds it, for example as a ghost overlay or an alternate take, and it is not part of the project. The backend keeps no record of it.
3. **Discard.** Discarding the candidate changes nothing in the project and needs no undo entry.
4. **Accept.** Acceptance is **one undoable frontend action** that **replaces the selected clip's notes** with `candidate.clip.notes` (D21). The clip keeps its own id, position and length. `source` and `modified` notes keep their ids, and `generated` notes get permanent frontend ids (D20). One undo restores the project exactly as it was before acceptance.
5. **Stale candidates.** Before accepting, the frontend compares a snapshot of every generation input it sent (the clip's notes and placement, the track role, the project key, and the options) with the project's current state (D22). If anything differs, the candidate is stale: the frontend discards it or asks again, and doesn't apply it. A candidate depends only on what was sent (§10.2), so this snapshot is complete.

## 12. v1 compatibility

* **No change to v1.** `POST /generate-pattern` keeps its current implementation, request, response and `model` values. v2 adds an endpoint and changes nothing about v1.
* **Golden-output tests are in place:** 84 recorded cases in `backend/tests/fixtures/v1_generate_pattern.json`, checked by `backend/tests/test_v1_golden.py`. **The fixtures stay unchanged.**
* **Content, not field order (D15).** `test_v1_golden.py` compares parsed JSON content only. The field-order assertion was removed, and the fixtures were not changed.

## 13. What the v2.0 model does, and doesn't do

`markov-notes` 1.4.0, implemented in `backend/variation.py` (1.0.0 was the first release; §14.3–§14.6 describe the changes):
* **Family:** a Markov chain, not a neural network. It learns only from the target clip's notes plus a built-in style prior, with no training corpus.
* **Learned statistics:** which beat positions get onsets, from the onset chain of the existing v1 model generalized to any clip length, weighted by how often the clip has onsets at each position in the bar (1.3.0); the bar positions the clip uses, as targets for rhythm-variation shifts (D25, 1.4.0); how pitch intervals move within the key, weighted by how often the clip uses each pitch class (1.2.0); and velocities by position in the bar and pitch, falling back to position in the beat and pitch, then (on drums) the pitch alone, then the beat position. That keeps accents and each drum instrument's level. These guide where notes are added or shifted, how notes are repitched, and how velocities change. The budget (§7.1) and the preserve table (§7.2) limit everything.
* **Can't produce:** phrase structure, harmony that follows a chord progression, chord re-voicing, coordination between tracks, swing or triplet feel, or style learned from real music. Those need context clips, chord input, or a model trained on a licensed MIDI corpus. None is part of this contract.

## 14. Evaluation

### Correctness (automated; blocks merging)

* **Validation:** every 422 rule in §3, §4, §8 and §9 has a test.
* **Property-based invariants** (`hypothesis`) over random valid requests:
  * the accounting rule (§6.3)
  * `modified + removed + generated ≤ E`
  * `amount = 0` returns the source unchanged
  * locked notes are identical in every field
  * the operations table (§7.2), checked through each `changed` list
  * note count unchanged under `pitches`, `rhythm` and `both`
  * the pitch sequence is kept under `pitches`
  * drum pitches never change
  * out-of-key source notes keep their pitch unless `pitch` is in `changed`
  * chosen pitches are in key and in range
  * every note ends within the clip, with no same-pitch overlap
  * output limits are respected
* **Determinism:**
  * parsed-JSON equality across two processes with different `PYTHONHASHSEED`
  * reordering the notes or locks in a request changes neither the output nor `candidateId`
  * changing any note changes `candidateId`
* **v1:** the golden tests and the existing v1 tests pass, with the fixtures unchanged.

### Musical quality (automated report; doesn't block merging at first)

* **Rhythm variation** (`pitches`): onset-histogram distance to the source, and how the share of changed notes rises with `amount`.
* **Melodic variation** (`rhythm`): share of stepwise motion, pitch-class histogram distance, and the share of chosen pitches in key (must be 100%).
* **Baselines:** each metric is compared with **copy** (the source unchanged) and **random** (random allowed operations within the same budget).
* **Thresholds** are set after the first baseline run (§14.2). Listening tests and in-app accept rates come later, and need a privacy and consent decision.

### 14.1 First quality report (`markov-notes` 1.0.0)

`python quality_report.py` in `backend/` ran over 100 seeds for each combination of 5 hand-written clips (drum groove, A-minor bass, A-minor lead melody, C-major pad chords, E-minor funk riff), 3 preserve modes, and amounts 0.25, 0.5 and 1.0. These numbers are from the 1.0.0 run, archived in `backend/quality/archive/report-1.0.0.md`. `backend/quality/report.md` now holds the 1.1.0 report.

**Random baseline:** the same engine with every learned choice made uniform. It edits the same number of notes, under the same rules, so differences show what learning from the clip contributes.

**Method:** every markov-notes sample is paired with a random sample on the same clip, amount and seed. A difference only counts when its 95% interval excludes zero.

**Results** (averaged over clips and amounts; "better" means closer to the source than random):

| Metric | Rhythm variation (`pitches`) | Melodic variation (`rhythm`) | Free variation (`none`) |
|---|---|---|---|
| Onset-position distance | no clear difference (−0.006 ± 0.006) | n/a (timing fixed) | better (−0.008 ± 0.005; small) |
| Pitch-class distance | n/a (pitches fixed) | **no clear difference** (−0.000 ± 0.007) | better (−0.014 ± 0.006; small) |
| Stepwise-motion share change | no clear difference | **better** (−0.049 ± 0.011) | **better** (−0.049 ± 0.008) |
| Pitch-range ratio | n/a | **better** (−0.191 ± 0.018) | **better** (−0.184 ± 0.017) |
| Velocity mean change | better (−0.243 ± 0.063) | better (−0.376 ± 0.063) | **better** (−1.639 ± 0.126) |
| Duration mean change | better (small) | n/a | better (−0.056 ± 0.005) |
| Chosen pitches in key | n/a | 100% (random also 100%) | 100% (random also 100%) |

* **Edit share:** the share of notes edited is 27%, 51% and 100% at amounts 0.25, 0.5 and 1.0. That's the exact budget, the same as random's.
* **Never worse on average:** averaged over clips, markov-notes is never significantly further from the source than random on any metric.
* **Bounds:** it sits between copy and random on every similarity metric. On the onset and pitch-class distributions it is only marginally better, or no better.

**Against the §14 bar** ("sits between copy and random, and clearly beats random on the melodic measures"):
* It meets the bar on stepwise motion and pitch range.
* It does **not** meet the bar on the pitch-class distribution in melodic variation. The interval-count pitch model doesn't keep a clip's pitch-class balance any better than uniform in-key choices do.

**Weaknesses found:**
1. **Accents get flattened.** On accented clips, markov-notes is significantly *worse* than random at keeping the velocity spread (the report's per-clip section):
   * drum groove: +2.292 ± 0.209 with velocity-only edits, and +1.400 ± 0.168 in rhythm variation (also +0.245 ± 0.117 on the velocity mean with velocity-only edits);
   * funk riff: about +0.5 in two modes.

   The cause is that velocity changes aim at the average velocity of the beat position, which mixes instruments and accents. On the drums, hats at 90 and kicks at 110–120 average 102, so hats get pushed up and kicks pulled down. The likely fix is a target per beat position *and pitch*, or a change that keeps each note's offset from that average.
2. **Rhythm variation timing.** Onsets move no more musically than random. A shift is always exactly ±1 grid step, and the onset model's preference between the two neighbours is weak.
3. **Melodic pitch-class balance.** As described above, no better than random on these clips, and worse than random on a held-out arpeggio (§14.3).

The per-clip section also flags three very small effects: bass stepwise motion +0.010, lead duration +0.007, and funk-riff pitch class +0.016. With about 100 comparisons at 95%, effects of that size are plausibly chance.

### 14.2 Proposed thresholds (not yet agreed)

These are regression guards based on the first run, not targets. Once agreed, they could be enforced by a `--check` option on the report script or a slow-test job.

| # | Proposed rule |
|---|---|
| T1 | Chosen pitches are 100% in key (already guaranteed by the property tests). |
| T2 | The share of notes edited equals the exact budget at every amount (already guaranteed by the property tests). |
| T3 | Averaged over clips, no metric in any mode is significantly worse than random. |
| T4 | Melodic and free variation: stepwise-motion change and pitch-range ratio are significantly better than random. |
| T5 | Free variation: velocity mean and spread changes are significantly better than random. |

**Improvement targets** (not thresholds): the follow-ups listed in §14.6, namely the fallback shift's stacking in single-line parts and the tie-break under D25. Weaknesses 1–3 in §14.1 are addressed by 1.1.0, 1.2.0, 1.3.0 and 1.4.0 (§14.3–§14.6). Any further fix changes model output, which means a version bump and new example files (§10.1, §6.1).

`markov-notes` 1.4.0 meets T4 and T5 on the fixture report (`backend/quality/report.md`), but **not T3**. The new-stacked-onsets metric added in 1.4.0 shows rhythm variation stacking more notes than random in single-line parts (+0.116 ± 0.033). That behaviour predates 1.4.0: 1.3.0 measured +0.099 ± 0.036 on the same metric. 1.4.0 reduces the absolute amount, but the gap to random remains (§14.6). On the held-out sets, T3 also fails on that metric and on a few small effects listed in §14.5–§14.6.

### 14.3 `markov-notes` 1.1.0: accents kept

**Change:** velocity edits used to aim at the average velocity of the note's position *in the beat*. That mixed instruments and accents: hats at 90 and kicks at 110–120 averaged 102. 1.1.0 aims at what the note's own group plays, using the most specific match available:
1. same position in the bar and same pitch (accent patterns repeat bar by bar);
2. same position in the beat and same pitch (on drums, the same instrument);
3. on drums, the same pitch anywhere;
4. the beat position;
5. the clip average.

Added notes take their velocity from the same lookup. Nothing else changed. The request, the response, the rules and the example's notes are identical. Only `model.version` and therefore `candidateId` changed (§6.1).

**Before and after** (100 seeds, same 5 clips; negative is closer to the source than random):



**Per-clip "significantly worse than random" list:** went from 8 entries to 2.
* **Removed:** every velocity entry (drum groove ×3, funk riff ×2) and two of the three tiny chance-level entries.
* **Remaining:** two tiny entries, at the chance level expected from about 100 comparisons: bass stepwise motion +0.007 ± 0.003 (+0.010 in 1.0.0), and pad onset distance +0.012 ± 0.011 (new).

**Held-out check:** to rule out tuning to these five clips, I compared both versions on three clips not used for tuning, now kept in `backend/quality/holdout_clips.json`. The 1.1.0 results for that set are archived in `backend/quality/archive/report-1.1.0-holdout.md`; the 1.0.0 side needs the 1.0.0 velocity rule. On velocity spread vs random, 1.0.0 was significantly *worse* on 4 of 6 cases, and 1.1.0 is significantly better on all 6.

| Clip | Mode | 1.0.0 | 1.1.0 |
|---|---|---|---|
| ghost-note groove | rhythm | worse | better |
| ghost-note groove | velocity only | worse | better |
| off-beat bass | rhythm | no clear difference | better |
| off-beat bass | velocity only | better | better |
| accented arpeggio | rhythm | worse | better |
| accented arpeggio | velocity only | worse | better |

**The held-out run also exposed a pre-existing problem, not caused by 1.1.0.** On the held-out arpeggio, markov-notes keeps the pitch-class mix significantly *worse* than random:
* +0.062 ± 0.010 in melodic variation, +0.031 ± 0.011 in free variation;
* 1.0.0 showed the same: +0.057 ± 0.013 and +0.023 ± 0.012.

So weakness 3 in §14.1 is worse than "no better than random" on strongly patterned lines. The likely cause is that the interval-count pitch model follows the *steps* between consecutive notes, not which pitches the line actually uses. It remains the top improvement target.

**One verdict moved the wrong way:**
* Rhythm-variation duration change went from a borderline "better" (−0.0054 ± 0.0032) to "no clear difference" (−0.0025 ± 0.0029).
* Duration logic doesn't read velocity targets. The new targets change which random draws later edits receive, so this is a fresh sample of a tiny effect, not a regression in duration handling.

### 14.4 `markov-notes` 1.2.0: the clip's pitch-class mix kept

**Change:** when the model chooses a pitch (a repitch, or an added melodic note), each candidate's weight is multiplied by **how many of the clip's notes share its pitch class, plus 0.25**. Previously every in-key candidate was weighted only by interval counts and closeness. That steered choices toward nearby passing tones the clip never plays, for example E and G around a D–F♯–A arpeggio. The +0.25 keeps in-key pitch classes the clip doesn't use possible but rare. Drums are unaffected, and nothing else changed.

**Method, set up to avoid tuning to the test:**
* The design was fixed before any measurement and was not tuned afterwards.
* Held-out set 2 (`backend/quality/holdout_clips_2.json`: pentatonic riff, walking bass, chorale-style line, broken chords) was written before the change and not run until the design was final. Its checksum was recorded first and verified before the run.
* Held-out set 1 had already shaped the diagnosis, so set 2 is the clean test.

**Before and after** (100 seeds; negative means closer to the source than random):

| Clip set | Mode | Metric | 1.1.0: markov − random | 1.2.0: markov − random |
|---|---|---|---|---|
| fixture clips (tuned on) | melodic | pitch-class distance | -0.003 ± 0.006 (no clear difference) | -0.035 ± 0.006 (yes) |
| fixture clips (tuned on) | free | pitch-class distance | -0.008 ± 0.006 (yes) | -0.032 ± 0.006 (yes) |
| fixture clips (tuned on) | melodic | stepwise-motion change | -0.053 ± 0.009 (yes) | -0.041 ± 0.009 (yes) |
| fixture clips (tuned on) | free | stepwise-motion change | -0.048 ± 0.008 (yes) | -0.040 ± 0.008 (yes) |
| fixture clips (tuned on) | melodic | pitch-range ratio | -0.187 ± 0.015 (yes) | -0.168 ± 0.016 (yes) |
| fixture clips (tuned on) | free | pitch-range ratio | -0.173 ± 0.017 (yes) | -0.161 ± 0.017 (yes) |
| held-out set 1 | melodic | pitch-class distance | +0.017 ± 0.010 (no) | -0.125 ± 0.010 (yes) |
| held-out set 1 | free | pitch-class distance | -0.010 ± 0.009 (yes) | -0.113 ± 0.009 (yes) |
| held-out set 1 | melodic | stepwise-motion change | +0.004 ± 0.008 (no clear difference) | -0.021 ± 0.008 (yes) |
| held-out set 1 | free | stepwise-motion change | +0.004 ± 0.007 (no clear difference) | -0.025 ± 0.006 (yes) |
| held-out set 1 | melodic | pitch-range ratio | -0.156 ± 0.027 (yes) | -0.115 ± 0.030 (yes) |
| held-out set 1 | free | pitch-range ratio | -0.170 ± 0.030 (yes) | -0.152 ± 0.032 (yes) |
| held-out set 2 (untouched until the design was fixed) | melodic | pitch-class distance | -0.016 ± 0.006 (yes) | -0.077 ± 0.007 (yes) |
| held-out set 2 (untouched until the design was fixed) | free | pitch-class distance | -0.009 ± 0.005 (yes) | -0.052 ± 0.006 (yes) |
| held-out set 2 (untouched until the design was fixed) | melodic | stepwise-motion change | -0.055 ± 0.006 (yes) | -0.059 ± 0.007 (yes) |
| held-out set 2 (untouched until the design was fixed) | free | stepwise-motion change | -0.043 ± 0.006 (yes) | -0.042 ± 0.006 (yes) |
| held-out set 2 (untouched until the design was fixed) | melodic | pitch-range ratio | -0.243 ± 0.018 (yes) | -0.258 ± 0.021 (yes) |
| held-out set 2 (untouched until the design was fixed) | free | pitch-range ratio | -0.217 ± 0.019 (yes) | -0.217 ± 0.020 (yes) |

**Summary:**
* **Pitch-class mix:** the advantage over random grew on every clip set. On held-out set 1, the result went from significantly *worse* than random to clearly better (+0.017 → −0.125).
* **Per-clip pitch-class entries** in the "worse than random" lists are gone. 1.1.0 had them on held-out set 1 (the arpeggio) and on held-out set 2 (pentatonic riff, walking bass).
* **Stepwise motion and pitch range:** better on the held-out sets. On the fixture clips the advantage over random shrank a little (stepwise −0.053 → −0.041, range −0.187 → −0.168) but stays clearly better. Weighting toward the clip's pitch classes sometimes picks a familiar pitch a little further away.
* **Other metrics** (velocity, onsets, durations) are unchanged within noise.

**Per held-out clip** (pitch-class distance, markov − random, 100 seeds):

| Clip | Mode | 1.1.0 | 1.2.0 |
|---|---|---|---|
| offbeat-bass | melodic | −0.028 ± 0.014 (better) | −0.110 ± 0.015 (better) |
| offbeat-bass | free | −0.050 ± 0.013 (better) | −0.100 ± 0.014 (better) |
| accent-arpeggio | melodic | +0.062 ± 0.010 (**worse**) | −0.141 ± 0.013 (better) |
| accent-arpeggio | free | +0.031 ± 0.011 (**worse**) | −0.125 ± 0.012 (better) |
| pentatonic-riff | melodic | +0.005 ± 0.013 (no clear difference) | −0.111 ± 0.013 (better) |
| pentatonic-riff | free | +0.016 ± 0.011 (**worse**) | −0.072 ± 0.012 (better) |
| walking-bass | melodic | −0.003 ± 0.010 (no clear difference) | −0.013 ± 0.010 (better) |
| walking-bass | free | +0.009 ± 0.009 (**worse**) | −0.000 ± 0.008 (no clear difference) |
| chorale-line | melodic | −0.070 ± 0.013 (better) | −0.162 ± 0.016 (better) |
| chorale-line | free | −0.062 ± 0.013 (better) | −0.128 ± 0.013 (better) |
| broken-chords | melodic | +0.003 ± 0.007 (no clear difference) | −0.019 ± 0.006 (better) |
| broken-chords | free | +0.002 ± 0.006 (no clear difference) | −0.007 ± 0.006 (better) |

* **1.2.0 is better than random on 11 of 12;** 1.1.0 was better on 4 and worse on 4.
* **The exception is the walking bass in free variation,** which went from worse to neutral, not better. A walking bass uses every scale degree about equally, so preferring the clip's pitch classes has little to work with there.
* **Regression guards:** `backend/tests/test_quality_report.py` covers the arpeggio (melodic) and the pentatonic riff (both modes). All three fail on the 1.1.0 rule.

**Still open (weakness 2, onset timing):** on held-out set 2, rhythm-variation onset distance is significantly *worse* than random (+0.004 ± 0.004), identically in 1.1.0 and 1.2.0. It's a small effect, consistent with the fixture results ("no clear difference"), but it's now the top improvement target.

**Archived reports:** 1.1.0 results for all three sets are archived in `backend/quality/archive/`. For held-out set 2, the 1.1.0 behaviour was reproduced by making the new factor constant, which is the same choice rule.

### 14.5 `markov-notes` 1.3.0: added notes follow the clip's rhythm

**Diagnosis.** Run on the development sets only (fixture, held-out 1 and 2):
* **Style prior:** turning it off made no measurable difference.
* **Free variation:** the onset chain knows only the position *within the beat*, so added notes couldn't favour the bar positions the clip actually uses. Adding that knowledge clearly helped.
* **Rhythm variation:** shifts are exactly ±1 grid step (D18). On an eighth-note clip with a sixteenth grid, both neighbours of a note are off-beats the clip never uses, so no choice of direction can help.
* **A rejected idea:** weighting *which* note gets shifted, toward notes with a neighbour position the clip uses, made rhythm variation significantly *worse* on two of three development sets. It was dropped.
* **A rejected shortcut:** shifting less and editing velocity instead would score better while defeating the point of rhythm variation. It wasn't tried.

**Change.** The onset weight for a grid step is now the Markov chain's probability **times how many of the clip's onsets fall on that position in the bar, plus 0.25**. That weight decides where added notes go and which way a shift moves. Nothing else changed.

**Method.** Held-out set 3 (`backend/quality/holdout_clips_3.json`: son-clave groove, half-time beat, off-beat chord stabs, dotted-eighth lead, sparse bass) was written before any diagnosis. Its checksum was recorded and verified, and it wasn't run until the design was fixed.

**Before and after** (onset-position distance, 100 seeds; negative means closer to the source than random):

| Clip set | Mode | 1.2.0: markov − random | 1.3.0: markov − random |
|---|---|---|---|
| fixture clips | free variation | -0.0147 ± 0.0044 (yes) | -0.0350 ± 0.0047 (yes) |
| fixture clips | rhythm variation | +0.0008 ± 0.0041 (no clear difference) | -0.0011 ± 0.0041 (no clear difference) |
| held-out set 1 | free variation | -0.0132 ± 0.0057 (yes) | -0.0366 ± 0.0061 (yes) |
| held-out set 1 | rhythm variation | +0.0008 ± 0.0059 (no clear difference) | -0.0007 ± 0.0059 (no clear difference) |
| held-out set 2 | free variation | -0.0243 ± 0.0045 (yes) | -0.0433 ± 0.0049 (yes) |
| held-out set 2 | rhythm variation | +0.0044 ± 0.0038 (no) | +0.0044 ± 0.0038 (no) |
| held-out set 3 (untouched until the design was fixed) | free variation | -0.0137 ± 0.0039 (yes) | -0.0305 ± 0.0043 (yes) |
| held-out set 3 (untouched until the design was fixed) | rhythm variation | +0.0035 ± 0.0034 (no) | +0.0019 ± 0.0034 (no clear difference) |

* **Free variation:** the onset advantage over random roughly doubles on every set, including untouched held-out set 3 (−0.0137 → −0.0305).
* **Free-variation regression guards:** two clips that 1.2.0 placed no better than random, the held-out ghost-note groove and the funk riff. They fail on the 1.2.0 rule.
* **Rhythm variation:** unchanged within noise. Held-out 3 moved from significantly worse than random to no clear difference. Held-out 2 is unchanged at +0.0044 ± 0.0038 (worse), as expected when both neighbours of a note are positions the clip never uses.
* **Other metrics:** unchanged except for chance-level flips. On held-out 3, the rhythm-variation duration change moved from no clear difference to "worse" (+0.0029 ± 0.0028, a borderline interval).
* **Pre-existing weaknesses** that held-out set 3 exposed, all present in 1.2.0 too:
  * the 6-note sparse bass is worse than random on stepwise motion (melodic and free) and on duration (rhythm variation), because there is very little to learn from;
  * the dotted-eighth lead is worse than random on rhythm-variation onsets.

**Archived reports:** the 1.2.0 reports for all four sets are in `backend/quality/archive/`. For held-out set 3, 1.2.0 was reproduced by removing the bar-position factor, which leaves 1.2.0's onset rule.

### 14.6 `markov-notes` 1.4.0: rhythm-variation shifts land on the clip's rhythm (D25)

**Change:** in rhythm variation a shift goes to the nearest position within one beat where the clip already has notes, falling back to ±1 grid step (§7.2). Free variation is unchanged.

**Refinement made during implementation (U12, since confirmed as D26):** applied literally, D25 created many accidental chords in lead and bass parts. A note would land exactly where another note starts. In a one-off measurement (60 seeds, amount 0.5), new stacked onsets per variation rose by roughly 4–10× over 1.3.0, for example 0.30 → 3.25 on the held-out arpeggio and 0.08 → 1.20 on the lead melody. So on `lead` and `bass` tracks, a position where another note already starts doesn't count as a candidate. With that refinement, stacking is at or below 1.3.0's level on every single-line clip. Drums, chords and pads may still stack, which is normal there.

**Method:**
* The rule and refinement were fixed on the development sets (fixture clips, held-out sets 1–3).
* Held-out set 4 (`backend/quality/holdout_clips_4.json`: house beat, dembow groove, eighth-note lead, swung piano comping, eighth-note pop bass) was written before any implementation. Its checksum was verified, and it wasn't run until the design was fixed.
* For held-out set 4, 1.3.0 was reproduced by bypassing D25.

**Before and after: absolute onset distance to the source in rhythm variation** (lower is closer; markov-notes, 100 seeds):

| Clip set | 1.3.0 | 1.4.0 | Change |
|---|---|---|---|
| fixture clips | 0.386 | 0.348 | -10% |
| held-out set 1 | 0.389 | 0.353 | -9% |
| held-out set 2 | 0.420 | 0.315 | -25% |
| held-out set 3 | 0.372 | 0.339 | -9% |
| held-out set 4 (untouched until the design was fixed) | 0.380 | 0.329 | -13% |

**Against random:** the random baseline follows the same rules, so it gains from D25 too. Here's what's left of the model's own advantage:

| Clip set | 1.3.0: markov − random | 1.4.0: markov − random |
|---|---|---|
| fixture clips | -0.0011 ± 0.0041 (no clear difference) | -0.0003 ± 0.0039 (no clear difference) |
| held-out set 1 | -0.0007 ± 0.0059 (no clear difference) | +0.0005 ± 0.0058 (no clear difference) |
| held-out set 2 | +0.0044 ± 0.0038 (no) | +0.0036 ± 0.0037 (no clear difference) |
| held-out set 3 | +0.0019 ± 0.0034 (no clear difference) | +0.0054 ± 0.0031 (no) |
| held-out set 4 (untouched until the design was fixed) | -0.0164 ± 0.0037 (yes) | +0.0031 ± 0.0024 (no) |

**What this shows:**
* **The rule works.** Rhythm-variation onsets end up 9–25% closer to the source on every set, including untouched held-out 4 (−13%). Without the single-line refinement the gains were larger (14–42% on the development sets), but at the cost of accidental chords.
* **Per clip on held-out 4:** the house beat improved the most (0.392 → 0.240 at amount 0.5). The dembow groove got *worse* (0.231 → 0.277), because its old one-step shifts happened to fit it better.
* **The model's own choices add nothing under the rule.** Against a random baseline that follows the same rule, markov-notes is neutral on three sets and slightly *worse* on held-out 3 and 4 (+0.0054, +0.0031). The likely cause is the tie-break between two equally near positions, which favours the clip's *most-used* position and over-concentrates notes there. The design was fixed before held-out 4 was run, so this wasn't tuned.
* **New metric, pre-existing problem:** "new stacked onsets (lead/bass)" is now in every report. It shows markov-notes stacking more notes than random in rhythm variation on 4 of 5 sets. This predates 1.4.0, and 1.4.0 reduces markov's absolute stacking on every set, measured by running the current report with D25 bypassed:

| Clip set | 1.3.0 markov / random | 1.4.0 markov / random |
|---|---|---|
| fixture clips | 0.309 / 0.210 | 0.268 / 0.152 |
| held-out set 1 | 0.217 / 0.192 | 0.195 / 0.163 |
| held-out set 2 | 0.138 / 0.112 | 0.101 / 0.078 |
| held-out set 3 | 0.000 / 0.000 | 0.000 / 0.000 |
| held-out set 4 | 0.315 / 0.232 | 0.250 / 0.197 |

  The cause is the ±1-step fallback, which has no single-line check and whose direction is weighted toward busy positions.

**Tests:**
* `backend/tests/test_shift_rule.py` pins down the nearest position, the tie between two equal distances, the fallback, the single-line skip, drum stacking, and that free variation still moves exactly one step.
* The property suite checks that every rhythm-variation move is either ±1 step or onto a used position within one beat, and that a D25 move never lands on another note's start in a single-line part. A later fallback shift may still land there, and the property allows exactly that.
* `backend/tests/test_quality_report.py` checks that D25 brings onsets significantly closer than with D25 switched off, on the held-out house beat and the fixture lead melody.
* Five planted bugs were each caught: farthest instead of nearest, no single-line check, no fallback, rule also applied in free variation, and D25 switched off.

**Follow-ups for a 1.5** (each would need a fresh held-out set): give the fallback shift the same single-line check, and make the tie-break neutral, or prefer the position that changes the clip's rhythm least.

**Archived reports:** the 1.3.0 reports for all five sets are in `backend/quality/archive/`. For held-out set 4, D25 was bypassed to reproduce 1.3.0. Those archives predate the stacked-onsets metric.

## 15. Unresolved decisions

None. U1–U10 became decisions D15–D24, U11 became D25, and U12 became D26.

## 16. Implementation plan (backend, v2.0)

Each step leaves v1 untouched, and the v1 golden tests pass with the fixtures unchanged.

| Step | Work | Acceptance criteria | Status |
|---|---|---|---|
| 1 | Request and response models plus validation for `POST /v2/generate`. Until step 3, a valid request returns the source unchanged, so the endpoint is **not announced to the frontend or documented as available** before step 3 is done. | Every rule in §3, §4, §8 and §9 has a passing 422 test, and a valid request returns 200 with the §5 shape. All existing backend tests pass. | **Done, not committed.** `backend/v2_schema.py`, `backend/v2_generate.py`, `backend/tests/test_v2_generate.py`. |
| 2 | Ids and provenance: canonicalization, `candidateId`, `gen-N` ids, `origin` and `changed`, `removedNotes`, accounting. | Tests show `candidateId` is the same for reordered notes and locks, and different when any note, option, seed or model version changes. The accounting rule holds on every test response. | **Done, not committed.** The accounting rule is checked on every response in the property-based suite. |
| 3 | Variation engine: budget, the seven operations, the preserve table, locks, key rules, the role rules for `drums`, all §3 and §8 constraints. | The `hypothesis` property tests in §14 pass with at least 500 examples per property. `amount = 0` returns the source unchanged. Out-of-key, locked and pitch-preserved notes keep their pitch. `GET /v2/capabilities` (§5.1) ships in this step. | **Done, not committed.** `backend/variation.py`, `backend/tests/test_variation_properties.py` (11 properties plus determinism, 500 examples each; also passed 5,000 random examples). |
| 4 | Determinism. | A test runs the same requests in two subprocesses with different `PYTHONHASHSEED` values and compares parsed JSON: they must be equal. Re-running with the returned seed reproduces the response. | **Done, not committed.** `backend/tests/test_v2_determinism.py` uses three processes with different hash seeds on 150 varied requests, checks that each process hashes strings differently, and replays a server-chosen seed in another process. |
| 5 | Documentation. | `backend/README.md` documents `/v2/generate` as implemented, with only the features that actually work, a runnable example request, and the §13 limitations. | **Done, not committed.** The runnable example is `backend/examples/variation_request.json`, with its exact response in `variation_response.json`. `backend/tests/test_docs_examples.py` keeps the README, the example files and this contract's §4, §5 and §5.1 JSON equal to the live endpoints. |
| 6 | Quality report. | A script prints the §14 musical metrics for the model and both baselines on fixture clips. Thresholds are proposed from its first run. | **Done, not committed.** `backend/quality_report.py`, clips in `backend/quality/clips.json`, current results in `backend/quality/report.md`, `report-holdout.md`, `report-holdout-2.md`, `report-holdout-3.md` and `report-holdout-4.md`, earlier versions in `backend/quality/archive/`, smoke and regression tests in `backend/tests/test_quality_report.py`. Results and proposed thresholds are in §14.1–§14.6. |

**Out of scope for this plan:**
* `new` and `continuation`
* several targets and context clips
* several candidates per request
* any frontend change
* any change to v1
