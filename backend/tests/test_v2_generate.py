"""POST /v2/generate and GET /v2/capabilities: validation, response shape, behaviour.

Rule references (section numbers) are to docs/AI_GENERATION_CONTRACT_V2.md.
"""

import copy
import json
import re

import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def valid_request():
    return {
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
                    {"id": "n4", "pitch": 74, "startTick": 1920, "durationTicks": 240, "velocity": 84},
                ],
            }
        ],
        "targetClipIds": ["c1"],
        "options": {
            "amount": 0.5,
            "preserve": "none",
            "locks": [{"clipId": "c1", "noteId": "n1"}],
            "quantizeTicks": 120,
        },
    }


def post(body):
    return client.post("/v2/generate", json=body)


def mutated(change):
    body = valid_request()
    change(body)
    return body


def note(body, index=0):
    return body["clips"][0]["notes"][index]


def grid_notes(count):
    """`count` non-overlapping notes: 128 pitches per 120-tick column."""
    return [
        {"id": f"m{i}", "pitch": i % 128, "startTick": (i // 128) * 120, "durationTicks": 120, "velocity": 64}
        for i in range(count)
    ]


# --- 422 cases ------------------------------------------------------------------

INVALID = {
    # §3 Note
    "note id empty": lambda b: note(b).update(id=""),
    "note id 65 chars": lambda b: note(b).update(id="x" * 65),
    "note id not a string": lambda b: note(b).update(id=1),
    "note id uses reserved gen- prefix": lambda b: note(b).update(id="gen-1"),
    "duplicate note id": lambda b: note(b, 1).update(id="n1"),
    "pitch below 0": lambda b: note(b).update(pitch=-1),
    "pitch above 127": lambda b: note(b).update(pitch=128),
    "pitch is bool": lambda b: note(b).update(pitch=True),
    "pitch is float": lambda b: note(b).update(pitch=69.0),
    "pitch is string": lambda b: note(b).update(pitch="69"),
    "startTick negative": lambda b: note(b).update(startTick=-1),
    "durationTicks zero": lambda b: note(b).update(durationTicks=0),
    "durationTicks negative": lambda b: note(b).update(durationTicks=-120),
    "velocity zero": lambda b: note(b).update(velocity=0),
    "velocity above 127": lambda b: note(b).update(velocity=128),
    "note ends past clip": lambda b: note(b, 3).update(startTick=15240, durationTicks=240),
    "note starts past clip": lambda b: note(b, 3).update(startTick=15360, durationTicks=1),
    "same-pitch overlap": lambda b: note(b, 1).update(pitch=69, startTick=120),
    "note missing field": lambda b: note(b).pop("velocity"),
    "note unknown field": lambda b: note(b).update(channel=1),
    "note snake_case field": lambda b: note(b).update(start_tick=note(b).pop("startTick")),
    # §3 Clip
    "clip id empty": lambda b: (b["clips"][0].update(id=""), b.update(targetClipIds=[""])),
    "clip trackId not in tracks": lambda b: b["clips"][0].update(trackId="t2"),
    "clip startTick negative": lambda b: b["clips"][0].update(startTick=-1),
    "clip startTick too large": lambda b: b["clips"][0].update(startTick=2_147_483_648),
    "clip lengthTicks zero": lambda b: b["clips"][0].update(lengthTicks=0, notes=[]),
    "clip lengthTicks over 64 bars": lambda b: b["clips"][0].update(lengthTicks=122_881),
    "clip has 2049 notes": lambda b: (
        b["clips"][0].update(lengthTicks=122_880, notes=grid_notes(2049)),
        b["options"].update(locks=[]),
    ),
    "clip unknown field": lambda b: b["clips"][0].update(color="red"),
    # §3 Track
    "track id empty": lambda b: (b["tracks"][0].update(id=""), b["clips"][0].update(trackId="")),
    "track name 65 chars": lambda b: b["tracks"][0].update(name="x" * 65),
    "track role unknown": lambda b: b["tracks"][0].update(role="vocals"),
    "track role missing": lambda b: b["tracks"][0].pop("role"),
    "track unknown field": lambda b: b["tracks"][0].update(muted=False),
    # §4 Request
    "mode missing": lambda b: b.pop("mode"),
    "mode new not in v2.0": lambda b: b.update(mode="new"),
    "mode continuation not in v2.0": lambda b: b.update(mode="continuation"),
    "style unknown": lambda b: b.update(style="polka"),
    "bpm below 40": lambda b: b.update(bpm=39),
    "bpm above 240": lambda b: b.update(bpm=241),
    "bpm is bool": lambda b: b.update(bpm=True),
    "timeSignature 3/4": lambda b: b.update(timeSignature=[3, 4]),
    "timeSignature wrong length": lambda b: b.update(timeSignature=[4, 4, 4]),
    "ppq not 480": lambda b: b.update(ppq=960),
    "seed negative": lambda b: b.update(seed=-1),
    "seed above 32 bits": lambda b: b.update(seed=2**32),
    "seed is float": lambda b: b.update(seed=1.5),
    "seed is bool": lambda b: b.update(seed=True),
    "key tonic unknown": lambda b: b["key"].update(tonic="H"),
    "key tonic flat spelling": lambda b: b["key"].update(tonic="Bb"),
    "key scale unknown": lambda b: b["key"].update(scale="dorian"),
    "key unknown field": lambda b: b["key"].update(mode="minor"),
    "tracks empty": lambda b: b.update(tracks=[]),
    "two tracks": lambda b: b["tracks"].append({"id": "t2", "role": "bass"}),
    "clips empty": lambda b: b.update(clips=[]),
    "two clips": lambda b: b["clips"].append(
        {"id": "c2", "trackId": "t1", "startTick": 0, "lengthTicks": 1920, "notes": []}
    ),
    "targetClipIds empty": lambda b: b.update(targetClipIds=[]),
    "targetClipIds two entries": lambda b: b.update(targetClipIds=["c1", "c1"]),
    "targetClipIds unknown clip": lambda b: b.update(targetClipIds=["c9"]),
    "quantizeTicks not allowed": lambda b: b["options"].update(quantizeTicks=100),
    "quantizeTicks triplet": lambda b: b["options"].update(quantizeTicks=160),
    "amount below 0": lambda b: b["options"].update(amount=-0.1),
    "amount above 1": lambda b: b["options"].update(amount=1.1),
    "amount is bool": lambda b: b["options"].update(amount=True),
    "amount is string": lambda b: b["options"].update(amount="0.5"),
    "preserve unknown": lambda b: b["options"].update(preserve="all"),
    "lock duplicate": lambda b: b["options"]["locks"].append({"clipId": "c1", "noteId": "n1"}),
    "lock clip not a target": lambda b: b["options"]["locks"].append({"clipId": "c9", "noteId": "n2"}),
    "lock note missing": lambda b: b["options"]["locks"].append({"clipId": "c1", "noteId": "n9"}),
    "lock missing noteId": lambda b: b["options"]["locks"][0].pop("noteId"),
    "lock unknown field": lambda b: b["options"]["locks"][0].update(reason="keep"),
    "options unknown field": lambda b: b["options"].update(lengthTicks=1920),
    "unknown top-level field": lambda b: b.update(temperature=0.7),
}

# Where each case must fail: the error's location, or a fragment of its message for
# cross-field rules that pydantic reports at the model level.
EXPECTED_ERROR = {
    'amount above 1': 'options.amount',
    'amount below 0': 'options.amount',
    'amount is bool': 'options.amount',
    'amount is string': 'options.amount',
    'bpm above 240': 'bpm',
    'bpm below 40': 'bpm',
    'bpm is bool': 'bpm',
    'clip has 2049 notes': 'clips.0.notes',
    'clip id empty': 'clips.0.id',
    'clip lengthTicks over 64 bars': 'clips.0.lengthTicks',
    'clip lengthTicks zero': 'clips.0.lengthTicks',
    'clip startTick negative': 'clips.0.startTick',
    'clip startTick too large': 'clips.0.startTick',
    'clip trackId not in tracks': "refers to track 't2', which is not in tracks",
    'clip unknown field': 'clips.0.color',
    'clips empty': 'clips',
    'duplicate note id': "duplicate note id 'n1'",
    'durationTicks negative': 'clips.0.notes.0.durationTicks',
    'durationTicks zero': 'clips.0.notes.0.durationTicks',
    'key scale unknown': 'key.scale',
    'key tonic flat spelling': 'key.tonic',
    'key tonic unknown': 'key.tonic',
    'key unknown field': 'key.mode',
    'lock clip not a target': "lock refers to clip 'c9', which is not a target clip",
    'lock duplicate': "duplicate lock 'c1'/'n1'",
    'lock missing noteId': 'options.locks.0.noteId',
    'lock note missing': "lock refers to note 'n9', which is not in clip 'c1'",
    'lock unknown field': 'options.locks.0.reason',
    'mode continuation not in v2.0': 'mode',
    'mode missing': 'mode',
    'mode new not in v2.0': 'mode',
    'note ends past clip': "note 'n4' ends at tick 15480, past the clip length",
    'note id 65 chars': 'clips.0.notes.0.id',
    'note id empty': 'clips.0.notes.0.id',
    'note id not a string': 'clips.0.notes.0.id',
    'note id uses reserved gen- prefix': "note id 'gen-1' must not start with 'gen-'",
    'note missing field': 'clips.0.notes.0.velocity',
    'note snake_case field': 'clips.0.notes.0.startTick',
    'note starts past clip': "note 'n4' ends at tick 15361, past the clip length",
    'note unknown field': 'clips.0.notes.0.channel',
    'options unknown field': 'options.lengthTicks',
    'pitch above 127': 'clips.0.notes.0.pitch',
    'pitch below 0': 'clips.0.notes.0.pitch',
    'pitch is bool': 'clips.0.notes.0.pitch',
    'pitch is float': 'clips.0.notes.0.pitch',
    'pitch is string': 'clips.0.notes.0.pitch',
    'ppq not 480': 'ppq must be 480',
    'preserve unknown': 'options.preserve',
    'quantizeTicks not allowed': 'quantizeTicks must be one of [60, 120, 240, 480]',
    'quantizeTicks triplet': 'quantizeTicks must be one of [60, 120, 240, 480]',
    'same-pitch overlap': "notes 'n1' and 'n2' overlap on pitch 69",
    'seed above 32 bits': 'seed',
    'seed is bool': 'seed',
    'seed is float': 'seed',
    'seed negative': 'seed',
    'startTick negative': 'clips.0.notes.0.startTick',
    'style unknown': 'style',
    'targetClipIds empty': 'targetClipIds',
    'targetClipIds two entries': 'targetClipIds',
    'targetClipIds unknown clip': 'targetClipIds must contain exactly the id',
    'timeSignature 3/4': 'timeSignature must be [4, 4]',
    'timeSignature wrong length': 'timeSignature must be [4, 4]',
    'track id empty': 'tracks.0.id',
    'track name 65 chars': 'tracks.0.name',
    'track role missing': 'tracks.0.role',
    'track role unknown': 'tracks.0.role',
    'track unknown field': 'tracks.0.muted',
    'tracks empty': 'tracks',
    'two clips': 'clips',
    'two tracks': 'tracks',
    'unknown top-level field': 'temperature',
    'velocity above 127': 'clips.0.notes.0.velocity',
    'velocity zero': 'clips.0.notes.0.velocity',
}


def test_every_invalid_case_has_an_expected_error():
    assert set(EXPECTED_ERROR) == set(INVALID)


@pytest.mark.parametrize("name", sorted(INVALID))
def test_invalid_request_is_rejected(name):
    response = post(mutated(INVALID[name]))
    assert response.status_code == 422, response.text
    errors = [
        ".".join(str(part) for part in error["loc"][1:]) + " " + error["msg"]
        for error in response.json()["detail"]
    ]
    assert any(EXPECTED_ERROR[name] in error for error in errors), errors


def test_rejects_non_object_body():
    assert post(["not", "an", "object"]).status_code == 422


def test_oversized_body_is_rejected_before_parsing():
    body = valid_request()
    body["tracks"][0]["name"] = "x" * 1_048_576  # would also fail validation, but never gets parsed
    response = post(body)
    assert response.status_code == 413
    assert "exceeds" in response.json()["detail"]


def test_body_limit_does_not_apply_to_v1():
    # v1 has no size limit; an over-long unknown field is ignored there, as before.
    response = client.post("/generate-pattern", json={"style": "balanced", "seed": 1, "pad": "x" * 1_048_576})
    assert response.status_code == 200


# --- valid boundaries -----------------------------------------------------------

VALID = {
    "only required fields": lambda b: [b.pop(k) for k in ("style", "bpm", "timeSignature", "ppq", "seed", "key", "options")],
    "empty clip": lambda b: (b["clips"][0].update(notes=[]), b["options"].update(locks=[])),
    "exactly 2048 notes": lambda b: (
        b["clips"][0].update(lengthTicks=122_880, notes=grid_notes(2048)),
        b["options"].update(locks=[]),
    ),
    "note ends exactly at clip end": lambda b: note(b, 3).update(startTick=15120, durationTicks=240),
    "same pitch touching, not overlapping": lambda b: note(b, 1).update(pitch=69, startTick=240),
    "chord: different pitches overlap": lambda b: note(b, 1).update(startTick=0),
    "amount given as int 0": lambda b: b["options"].update(amount=0),
    "amount given as int 1": lambda b: b["options"].update(amount=1),
    "every quantize value 60": lambda b: b["options"].update(quantizeTicks=60),
    "every quantize value 480": lambda b: b["options"].update(quantizeTicks=480),
    "preserve both": lambda b: b["options"].update(preserve="both"),
    "drums role": lambda b: b["tracks"][0].update(role="drums"),
    "track without name": lambda b: b["tracks"][0].pop("name"),
    "seed 0": lambda b: b.update(seed=0),
    "seed max": lambda b: b.update(seed=2**32 - 1),
    "64-bar clip": lambda b: b["clips"][0].update(lengthTicks=122_880),
    "clip at song start": lambda b: b["clips"][0].update(startTick=0),
    "64-character ids": lambda b: (
        b["tracks"][0].update(id="t" * 64),
        b["clips"][0].update(trackId="t" * 64),
    ),
}


@pytest.mark.parametrize("name", sorted(VALID))
def test_valid_request_is_accepted(name):
    response = post(mutated(VALID[name]))
    assert response.status_code == 200, response.text


def test_defaults_are_filled_in():
    body = post(mutated(VALID["only required fields"])).json()
    assert body["style"] == "balanced"
    assert body["bpm"] == 120
    assert 0 <= body["seed"] <= 2**32 - 1


# --- response shape and behaviour ----------------------------------------------


def test_response_shape():
    body = post(valid_request()).json()

    assert set(body) == {"apiVersion", "mode", "seed", "style", "bpm", "model", "candidates", "warnings"}
    assert body["apiVersion"] == "2.0"
    assert body["mode"] == "variation"
    assert body["seed"] == 42
    assert len(body["candidates"]) == 1

    candidate = body["candidates"][0]
    assert set(candidate) == {"candidateId", "sourceClipId", "clip", "removedNotes", "usedContextClipIds"}
    assert re.fullmatch(r"cand-[0-9a-f]{16}", candidate["candidateId"])
    assert candidate["sourceClipId"] == "c1"
    assert candidate["clip"]["trackId"] == "t1"
    assert candidate["clip"]["startTick"] == 15360
    assert candidate["clip"]["lengthTicks"] == 15360
    assert "id" not in candidate["clip"]  # permanent ids are the frontend's
    assert candidate["removedNotes"] == []
    assert candidate["usedContextClipIds"] == []


def test_model_metadata_names_the_markov_model():
    body = post(valid_request()).json()
    assert body["model"] == {
        "id": "markov-notes",
        "version": "1.4.0",
        "family": "markov-chain",
        "neural": False,
        "trainedOn": "the target clip's notes plus built-in style priors",
    }


def test_amount_zero_returns_source_unchanged_and_sorted():
    request = valid_request()
    request["options"]["amount"] = 0
    request["clips"][0]["notes"].reverse()
    request["clips"][0]["notes"].append({"id": "a", "pitch": 60, "startTick": 0, "durationTicks": 120, "velocity": 70})
    body = post(request).json()
    notes = body["candidates"][0]["clip"]["notes"]

    source = {n["id"]: n for n in request["clips"][0]["notes"]}
    assert [n["id"] for n in notes] == ["a", "n1", "n2", "n3", "n4"]  # (startTick, pitch, id) order
    for n in notes:
        assert n["origin"] == "source"
        assert "changed" not in n
        assert {k: v for k, v in n.items() if k != "origin"} == source[n["id"]]
    assert body["candidates"][0]["removedNotes"] == []
    assert body["warnings"] == []


def test_variation_changes_something_at_full_amount():
    request = valid_request()
    request["options"].update(amount=1, locks=[])
    for seed in range(20):
        request["seed"] = seed
        notes = post(request).json()["candidates"][0]["clip"]["notes"]
        assert any(n["origin"] != "source" for n in notes)


@pytest.mark.parametrize("preserve", ["pitches", "both"])
def test_out_of_key_note_keeps_pitch_when_pitch_preserved(preserve):
    request = valid_request()
    request["options"].update(amount=1, preserve=preserve)
    for seed in range(20):
        request["seed"] = seed
        notes = post(request).json()["candidates"][0]["clip"]["notes"]
        assert next(n for n in notes if n["id"] == "n3")["pitch"] == 70  # B-flat, outside A minor


def test_out_of_key_note_keeps_pitch_when_locked():
    request = valid_request()
    request["options"].update(amount=1, locks=[{"clipId": "c1", "noteId": "n3"}])
    for seed in range(20):
        request["seed"] = seed
        notes = post(request).json()["candidates"][0]["clip"]["notes"]
        assert next(n for n in notes if n["id"] == "n3") == {
            "id": "n3", "pitch": 70, "startTick": 960, "durationTicks": 480, "velocity": 90, "origin": "source"
        }


@pytest.mark.parametrize(
    "change, warning",
    [
        (lambda b: b["options"].update(locks=[{"clipId": "c1", "noteId": f"n{i}"} for i in range(1, 5)]),
         "nothing to vary: every note is locked"),
        (lambda b: (b["clips"][0].update(notes=[]), b["options"].update(locks=[])),
         "nothing to vary: the clip has no notes"),
        (lambda b: b["tracks"][0].update(role="drums"), "key is ignored on drums tracks"),
        (lambda b: (b["tracks"][0].update(role="drums"), b["options"].update(preserve="rhythm")),
         "preserve 'rhythm' on a drums track allows velocity changes only"),
    ],
    ids=["all locked", "empty clip", "key on drums", "rhythm on drums"],
)
def test_warnings(change, warning):
    assert warning in post(mutated(change)).json()["warnings"]


def test_budget_shortfall_is_reported(monkeypatch):
    # Only "shift" allowed, and the single note fills the whole clip, so no shift fits.
    import variation

    monkeypatch.setitem(variation.OPERATION_WEIGHTS, "pitches", {"shift": 1.0})
    request = valid_request()
    request["clips"][0].update(lengthTicks=480, notes=[
        {"id": "k", "pitch": 69, "startTick": 0, "durationTicks": 480, "velocity": 100},
    ])
    request["options"].update(amount=1, preserve="pitches", locks=[], quantizeTicks=480)
    body = post(request).json()
    assert body["candidates"][0]["clip"]["notes"][0]["origin"] == "source"
    assert "applied 0 of 1 budgeted edits; the rest were blocked by the clip's constraints" in body["warnings"]


def test_capabilities():
    response = client.get("/v2/capabilities")
    assert response.status_code == 200
    assert response.json() == {
        "apiVersion": "2.0",
        "modes": {
            "variation": {
                "roles": ["drums", "bass", "chords", "lead", "pad", "other"],
                "preserve": ["none", "pitches", "rhythm", "both"],
            }
        },
        "ppq": 480,
        "timeSignatures": [[4, 4]],
        "quantizeTicks": [60, 120, 240, 480],
        "limits": {
            "tracks": 1, "clips": 1, "targetClips": 1, "notesPerClip": 2048,
            "maxClipLengthTicks": 122880, "maxBodyBytes": 1048576,
        },
        "models": [{"id": "markov-notes", "version": "1.4.0", "family": "markov-chain", "neural": False}],
    }


def test_capabilities_match_what_the_endpoint_accepts():
    caps = client.get("/v2/capabilities").json()
    for role in caps["modes"]["variation"]["roles"]:
        for preserve in caps["modes"]["variation"]["preserve"]:
            for quantize in caps["quantizeTicks"]:
                request = valid_request()
                request["tracks"][0]["role"] = role
                request["options"].update(preserve=preserve, quantizeTicks=quantize)
                assert post(request).status_code == 200, (role, preserve, quantize)


# --- determinism and candidate ids (§6.1, §10.1) --------------------------------


def candidate_id(request):
    return post(request).json()["candidates"][0]["candidateId"]


def test_same_request_gives_identical_parsed_json():
    assert post(valid_request()).json() == post(valid_request()).json()


def test_omitted_seed_is_returned_and_reproduces_response():
    request = valid_request()
    del request["seed"]
    first = post(request).json()
    replay = post({**request, "seed": first["seed"]}).json()
    assert replay == first


def test_candidate_id_ignores_note_lock_and_field_order():
    request = valid_request()
    request["clips"][0]["notes"].append({"id": "n5", "pitch": 76, "startTick": 2400, "durationTicks": 120, "velocity": 80})
    request["options"]["locks"].append({"clipId": "c1", "noteId": "n5"})

    reordered = copy.deepcopy(request)
    reordered["clips"][0]["notes"].reverse()
    reordered["options"]["locks"].reverse()
    reordered = json.loads(json.dumps(dict(reversed(list(reordered.items())))))

    assert candidate_id(reordered) == candidate_id(request)


def test_candidate_id_ignores_explicit_defaults():
    minimal = mutated(VALID["only required fields"])
    explicit = copy.deepcopy(minimal)
    explicit.update(style="balanced", bpm=120, timeSignature=[4, 4], ppq=480, key=None,
                    options={"amount": 0.3, "preserve": "none", "locks": [], "quantizeTicks": 120})
    minimal["seed"] = explicit["seed"] = 9
    assert candidate_id(explicit) == candidate_id(minimal)


def test_candidate_id_depends_on_model_id_and_version():
    import v2_generate
    from v2_schema import GenerateRequest

    request = GenerateRequest.model_validate(valid_request())
    base = v2_generate.MODEL
    ids = {
        v2_generate.candidate_id(request, 42, model)
        for model in (base, base.model_copy(update={"version": "1.0.1"}), base.model_copy(update={"id": "other"}))
    }
    assert len(ids) == 3


@pytest.mark.parametrize(
    "change",
    [
        lambda b: note(b, 1).update(velocity=89),
        lambda b: note(b, 1).update(id="n2b"),
        lambda b: b.update(seed=43),
        lambda b: b["options"].update(amount=0.6),
        lambda b: b["options"].update(locks=[]),
        lambda b: b["clips"][0].update(startTick=0),
        lambda b: b.update(style="beat"),
        lambda b: b.update(key=None),
    ],
    ids=["note velocity", "note id", "seed", "amount", "locks", "clip position", "style", "key"],
)
def test_candidate_id_changes_with_content(change):
    assert candidate_id(mutated(change)) != candidate_id(valid_request())
