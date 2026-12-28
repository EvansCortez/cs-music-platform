"""Deterministic tests for decision D25 (markov-notes 1.4.0): rhythm-variation shift targets.

The property tests check that every shift is legal; these check the parts no statistic can:
that the *nearest* used position wins, ties, the ±1-step fallback, and the single-line rule.
Only "shift" is allowed, and every note but one is locked, so the outcome is fully determined.
"""

import pytest

import variation
import v2_generate
from v2_schema import GenerateRequest


@pytest.fixture(autouse=True)
def shifts_only(monkeypatch):
    monkeypatch.setitem(variation.OPERATION_WEIGHTS, "pitches", {"shift": 1.0})
    monkeypatch.setattr(variation, "EXTRA_VELOCITY_CHANCE", 0.0)


def shifted_start(notes, role="lead", target="m", seed=0, quantize=120):
    body = {
        "mode": "variation", "seed": seed,
        "tracks": [{"id": "t", "role": role}],
        "clips": [{"id": "c", "trackId": "t", "startTick": 0, "lengthTicks": 3840,
                   "notes": [{"id": i, "pitch": p, "startTick": s, "durationTicks": 60, "velocity": 90}
                             for i, p, s in notes]}],
        "targetClipIds": ["c"],
        "options": {"amount": 1.0, "preserve": "pitches", "quantizeTicks": quantize,
                    "locks": [{"clipId": "c", "noteId": i} for i, _, _ in notes if i != target]},
    }
    response = v2_generate.generate(GenerateRequest.model_validate(body))
    return next(n.start_tick for n in response.candidates[0].clip.notes if n.id == target)


# Used positions in the bar: 0 and 480 (from a, b). The moving note m is in bar 2.

def test_moves_to_the_nearest_used_position():
    # m at 1920+300: used positions in reach are 1920 (300 away) and 2400 (180 away).
    for seed in range(20):
        assert shifted_start([("a", 60, 0), ("b", 62, 480), ("m", 64, 2220)], seed=seed) == 2400


def test_equal_distance_tie_goes_either_way_but_only_to_those_two():
    # m at 1920+240: 1920 and 2400 are both 240 away.
    results = {shifted_start([("a", 60, 0), ("b", 62, 480), ("m", 64, 2160)], seed=s) for s in range(40)}
    assert results <= {1920, 2400} and len(results) == 2


def test_falls_back_to_one_grid_step_when_no_used_position_is_within_a_beat():
    # Only used position is 0 (from a); m at 1920+960 is more than a beat from 1920 and 3840.
    for seed in range(20):
        start = shifted_start([("a", 60, 0), ("m", 64, 2880)], seed=seed)
        assert start in (2880 - 120, 2880 + 120)


def test_single_line_parts_skip_a_position_another_note_starts_on():
    # Nearest used position 2400 is taken by locked note c, so a lead moves to 1920 instead.
    # (c is pitched above m, so the pitch-order rule alone wouldn't block 2400; the single-line rule does.)
    notes = [("a", 60, 0), ("b", 62, 480), ("c", 67, 2400), ("m", 64, 2220)]
    for seed in range(20):
        assert shifted_start(notes, role="lead", seed=seed) == 1920


def test_drums_may_stack_on_a_taken_position():
    # Stacking is normal on drums (e.g. kick with hat): the nearest position is used even if taken.
    # c is pitched above m so landing beside it keeps the pitch order that rhythm variation preserves.
    notes = [("a", 36, 0), ("b", 38, 480), ("c", 49, 2400), ("m", 46, 2220)]
    for seed in range(20):
        assert shifted_start(notes, role="drums", seed=seed) == 2400


def test_free_variation_still_shifts_exactly_one_grid_step(monkeypatch):
    monkeypatch.setitem(variation.OPERATION_WEIGHTS, "none", {"shift": 1.0})
    body = {
        "mode": "variation", "seed": 3,
        "tracks": [{"id": "t", "role": "lead"}],
        "clips": [{"id": "c", "trackId": "t", "startTick": 0, "lengthTicks": 3840, "notes": [
            {"id": "a", "pitch": 60, "startTick": 0, "durationTicks": 60, "velocity": 90},
            {"id": "b", "pitch": 62, "startTick": 480, "durationTicks": 60, "velocity": 90},
            {"id": "m", "pitch": 64, "startTick": 2220, "durationTicks": 60, "velocity": 90}]}],
        "targetClipIds": ["c"],
        "options": {"amount": 1.0, "preserve": "none", "quantizeTicks": 120,
                    "locks": [{"clipId": "c", "noteId": "a"}, {"clipId": "c", "noteId": "b"}]},
    }
    for seed in range(20):
        body["seed"] = seed
        notes = v2_generate.generate(GenerateRequest.model_validate(body)).candidates[0].clip.notes
        start = next(n.start_tick for n in notes if n.id == "m")
        assert start in (2220 - 120, 2220 + 120)
