"""Property-based tests for single-clip variation (contract sections 6.3, 7 and 14).

Every check_* property runs on each of 500 generated valid requests, in one
Hypothesis test so the requests are generated once. A failure names the property
in its traceback. The default "ci" profile is derandomized, so runs are
repeatable, and it doesn't shrink failures: shrinking these requests can take
Hypothesis about five minutes, so a failure is reported at once with the
unshrunk falsifying example. The "explore" profile searches more widely and does
shrink, to a minimal example:

    HYPOTHESIS_PROFILE=explore python -m pytest tests/test_variation_properties.py
"""

import copy
import os

from fractions import Fraction
import math

from hypothesis import HealthCheck, Phase, given, settings
from hypothesis import strategies as st

import variation
import v2_generate
from v2_schema import QUANTIZE_VALUES, GenerateRequest

settings.register_profile(
    "ci",
    max_examples=500,
    deadline=None,
    database=None,
    derandomize=True,
    phases=[Phase.explicit, Phase.reuse, Phase.generate],
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile(
    "explore",
    max_examples=5000,
    deadline=None,
    database=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))

ROLES = ["drums", "bass", "chords", "lead", "pad", "other"]
FIELDS = ("pitch", "startTick", "durationTicks", "velocity")
ALLOWED_CHANGES = {
    "none": {"pitch", "startTick", "durationTicks", "velocity"},
    "pitches": {"startTick", "durationTicks", "velocity"},
    "rhythm": {"pitch", "velocity"},
    "both": {"velocity"},
}


@st.composite
def requests(draw):
    q = draw(st.sampled_from(QUANTIZE_VALUES))
    length = draw(st.one_of(st.sampled_from([480, 1920, 3840, 7680]), st.integers(1, 8000)))

    notes = []
    for i in range(draw(st.integers(0, 32))):
        pitch = draw(st.one_of(st.integers(40, 80), st.sampled_from([0, 1, 126, 127])))
        if draw(st.booleans()) and length > q:
            start = draw(st.integers(0, (length - 1) // q)) * q
        else:
            start = draw(st.integers(0, length - 1))
        room = length - start
        if draw(st.booleans()):
            duration = min(room, draw(st.integers(1, 4)) * q)
        else:
            duration = draw(st.integers(1, room))
        if any(n["pitch"] == pitch and start < n["startTick"] + n["durationTicks"] and n["startTick"] < start + duration
               for n in notes):
            continue  # keep the request valid: no same-pitch overlaps
        notes.append({"id": f"n{i}", "pitch": pitch, "startTick": start, "durationTicks": duration,
                      "velocity": draw(st.integers(1, 127))})

    ids = [n["id"] for n in notes]
    locks = draw(st.lists(st.sampled_from(ids), unique=True)) if ids else []
    key = draw(st.one_of(
        st.none(),
        st.fixed_dictionaries({"tonic": st.sampled_from(variation.TONICS), "scale": st.sampled_from(["major", "minor"])}),
    ))
    return {
        "mode": "variation",
        "style": draw(st.sampled_from(["balanced", "melodic", "beat", "ambient"])),
        "seed": draw(st.integers(0, 2**32 - 1)),
        "key": key,
        "tracks": [{"id": "t1", "role": draw(st.sampled_from(ROLES))}],
        "clips": [{"id": "c1", "trackId": "t1", "startTick": draw(st.integers(0, 10**6)),
                   "lengthTicks": length, "notes": draw(st.permutations(notes))}],
        "targetClipIds": ["c1"],
        "options": {
            "amount": draw(st.one_of(st.sampled_from([0.0, 0.3, 0.5, 1.0]), st.floats(0, 1))),
            "preserve": draw(st.sampled_from(["none", "pitches", "rhythm", "both"])),
            "locks": [{"clipId": "c1", "noteId": note_id} for note_id in locks],
            "quantizeTicks": q,
        },
    }


def run(body):
    request = GenerateRequest.model_validate(body)
    response = v2_generate.generate(request)
    return response.model_dump(mode="json", by_alias=True, exclude_none=True)


def parts(body):
    response = run(body)
    candidate = response["candidates"][0]
    source = {n["id"]: n for n in body["clips"][0]["notes"]}
    notes = candidate["clip"]["notes"]
    return response, candidate, source, notes


def unlocked_count(body):
    locked = {lock["noteId"] for lock in body["options"]["locks"]}
    return sum(1 for n in body["clips"][0]["notes"] if n["id"] not in locked)


def strip(note):
    return {k: note[k] for k in ("id",) + FIELDS}


# --- 6.3 accounting and ids -------------------------------------------------------


def check_every_source_note_accounted_for_exactly_once(body):
    _, candidate, source, notes = parts(body)
    kept = [n["id"] for n in notes if n["origin"] in ("source", "modified")]
    removed = [r["noteId"] for r in candidate["removedNotes"]]
    assert sorted(kept + removed) == sorted(source)
    assert len(set(kept + removed)) == len(kept) + len(removed)

    generated = [n for n in notes if n["origin"] == "generated"]
    by_position = sorted(generated, key=lambda n: (n["startTick"], n["pitch"]))
    assert [n["id"] for n in by_position] == [f"gen-{i}" for i in range(1, len(generated) + 1)]
    assert all(r == {"clipId": "c1", "noteId": r["noteId"], "reason": "dropped"} for r in candidate["removedNotes"])
    source_order = [n["id"] for n in sorted(source.values(), key=lambda n: (n["startTick"], n["pitch"], n["id"]))]
    assert removed == [note_id for note_id in source_order if note_id in set(removed)]


def expected_budget(amount, unlocked):
    """Independent oracle for E = ceil(amount x U), exact for the decimal value sent in JSON."""
    return math.ceil(Fraction(repr(float(amount))) * unlocked)


def check_edit_budget_is_respected(body):
    response, candidate, _, notes = parts(body)
    budget = expected_budget(body["options"]["amount"], unlocked_count(body))
    edits = sum(n["origin"] in ("modified", "generated") for n in notes) + len(candidate["removedNotes"])
    shortfall = f"applied {edits} of {budget} budgeted edits; the rest were blocked by the clip's constraints"
    if edits < budget:
        assert shortfall in response["warnings"]  # a shortfall must be reported, with the exact numbers
    else:
        assert edits == budget
        assert not any(w.startswith("applied ") for w in response["warnings"])


def check_amount_zero_returns_source_unchanged(body):
    body = copy.deepcopy(body)
    body["options"]["amount"] = 0.0
    _, candidate, source, notes = parts(body)
    assert candidate["removedNotes"] == []
    assert all(n["origin"] == "source" for n in notes)
    assert sorted((strip(n) for n in notes), key=lambda n: n["id"]) == sorted(source.values(), key=lambda n: n["id"])


def check_locked_notes_are_unchanged(body):
    _, _, source, notes = parts(body)
    by_id = {n["id"]: n for n in notes}
    for lock in body["options"]["locks"]:
        note = by_id[lock["noteId"]]
        assert note["origin"] == "source"
        assert strip(note) == source[lock["noteId"]]


# --- 7.2 operations ---------------------------------------------------------------


def check_changed_lists_exactly_the_fields_that_differ(body):
    _, _, source, notes = parts(body)
    for n in notes:
        if n["origin"] == "generated":
            assert "changed" not in n
            continue
        differing = [f for f in FIELDS if n[f] != source[n["id"]][f]]
        if n["origin"] == "source":
            assert differing == [] and "changed" not in n
        else:
            assert differing and n["changed"] == differing


def check_preserve_mode_limits_operations_and_note_count(body):
    _, candidate, source, notes = parts(body)
    preserve, role = body["options"]["preserve"], body["tracks"][0]["role"]
    allowed = set(ALLOWED_CHANGES[preserve])
    if role == "drums":
        allowed.discard("pitch")
    for n in notes:
        assert set(n.get("changed", [])) <= allowed
    if preserve != "none":
        assert len(notes) == len(source)
        assert candidate["removedNotes"] == []
        assert all(n["origin"] != "generated" for n in notes)


def check_operation_sizes(body):
    _, _, source, notes = parts(body)
    q = body["options"]["quantizeTicks"]
    for n in notes:
        if n["origin"] != "modified":
            continue
        old = source[n["id"]]
        if "startTick" in n["changed"]:
            moved = abs(n["startTick"] - old["startTick"])
            if body["options"]["preserve"] == "pitches" and moved != q:
                # D25: rhythm variation may move up to one beat, onto a position the clip uses.
                used = {m["startTick"] % 1920 for m in source.values()}
                assert moved <= 480 and n["startTick"] % 1920 in used
                if body["tracks"][0]["role"] in ("lead", "bass"):
                    # Single-line parts: a D25 move never lands where another note starts. A later
                    # ±1-step fallback shift (unchanged from 1.3.0) may still land on it, so any note
                    # sharing this start must itself have moved by exactly one grid step.
                    for m in notes:
                        if m is n or m["startTick"] != n["startTick"]:
                            continue
                        assert m["origin"] == "modified" and "startTick" in m["changed"]
                        assert abs(m["startTick"] - source[m["id"]]["startTick"]) == q
            else:
                assert moved == q
            assert n["durationTicks"] == old["durationTicks"] or "durationTicks" in n["changed"]
        if "durationTicks" in n["changed"]:
            assert n["durationTicks"] % q == 0 and n["durationTicks"] >= q
        if "velocity" in n["changed"]:
            assert 1 <= abs(n["velocity"] - old["velocity"]) <= 16


def check_pitch_sequence_kept_under_preserve_pitches(body):
    body = copy.deepcopy(body)
    body["options"]["preserve"] = "pitches"
    _, _, source, notes = parts(body)

    def sequence(items):
        return [n["pitch"] for n in sorted(items, key=lambda n: (n["startTick"], n["pitch"]))]

    assert sequence(notes) == sequence(source.values())


# --- 7.3 pitch choice, drums ------------------------------------------------------


def check_drum_pitches_never_change(body):
    body = copy.deepcopy(body)
    body["tracks"][0]["role"] = "drums"
    _, _, source, notes = parts(body)
    source_pitches = {n["pitch"] for n in source.values()}
    for n in notes:
        if n["origin"] == "generated":
            assert n["pitch"] in source_pitches
        else:
            assert n["pitch"] == source[n["id"]]["pitch"]


def check_chosen_pitches_follow_key_and_range(body):
    _, _, source, notes = parts(body)
    if body["tracks"][0]["role"] == "drums" or not source:
        return
    pitches = [n["pitch"] for n in source.values()]
    low, high = max(0, min(pitches) - 5), min(127, max(pitches) + 5)
    if body["key"]:
        tonic = variation.TONICS.index(body["key"]["tonic"])
        classes = {(tonic + s) % 12 for s in variation.SCALES[body["key"]["scale"]]}
    else:
        classes = {p % 12 for p in pitches}
    for n in notes:
        chosen = n["origin"] == "generated" or "pitch" in n.get("changed", [])
        if chosen:
            assert n["pitch"] % 12 in classes
            assert low <= n["pitch"] <= high
        elif n["origin"] != "generated":
            assert n["pitch"] == source[n["id"]]["pitch"]  # out-of-key notes are never "corrected"


# --- section 3 / 8 constraints, placement ------------------------------------------


def check_notes_stay_valid(body):
    _, candidate, _, notes = parts(body)
    length, q = body["clips"][0]["lengthTicks"], body["options"]["quantizeTicks"]
    assert len(notes) <= 2048
    assert notes == sorted(notes, key=lambda n: (n["startTick"], n["pitch"], n["id"]))
    for n in notes:
        assert 0 <= n["pitch"] <= 127 and 1 <= n["velocity"] <= 127
        assert n["startTick"] >= 0 and n["durationTicks"] > 0
        assert n["startTick"] + n["durationTicks"] <= length
        if n["origin"] == "generated":
            assert n["startTick"] % q == 0 and n["durationTicks"] % q == 0
    by_pitch = sorted(notes, key=lambda n: (n["pitch"], n["startTick"]))
    for a, b in zip(by_pitch, by_pitch[1:]):
        if a["pitch"] == b["pitch"]:
            assert b["startTick"] >= a["startTick"] + a["durationTicks"]

    clip = body["clips"][0]
    assert {k: candidate["clip"][k] for k in ("trackId", "startTick", "lengthTicks")} == {
        "trackId": clip["trackId"], "startTick": clip["startTick"], "lengthTicks": clip["lengthTicks"]
    }
    assert candidate["usedContextClipIds"] == []


def check_deterministic_and_independent_of_input_order(body, shuffler):
    first = run(body)
    assert run(copy.deepcopy(body)) == first

    reordered = copy.deepcopy(body)
    shuffler.shuffle(reordered["clips"][0]["notes"])
    shuffler.shuffle(reordered["options"]["locks"])
    assert run(reordered) == first


CHECKS = [value for name, value in sorted(globals().items()) if name.startswith("check_") and name != "check_deterministic_and_independent_of_input_order"]


def test_all_properties_are_registered():
    assert len(CHECKS) == 11


@given(requests(), st.randoms(use_true_random=False))
def test_variation_properties(body, shuffler):
    for check in CHECKS:
        check(body)
    check_deterministic_and_independent_of_input_order(body, shuffler)


def test_edit_budget_is_exact_for_float_traps():
    # The first five are real float traps: e.g. 0.14 * 50 == 7.000000000000001, so a float ceil gives 8.
    cases = {(0.14, 50): 7, (0.28, 25): 7, (0.28, 50): 14, (0.56, 25): 14, (0.56, 50): 28,
             (1.0, 2048): 2048, (0.0, 2048): 0, (0.5, 3): 2, (0.01, 1): 1, (1.0, 0): 0}
    for (amount, unlocked), expected in cases.items():
        assert variation.edit_budget(amount, unlocked) == expected, (amount, unlocked)
        assert expected_budget(amount, unlocked) == expected
