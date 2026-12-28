"""Smoke tests for quality_report.py (plan step 6): it runs, its baselines are what they claim to be."""

import json

import pytest

import quality_report as Q


@pytest.fixture(scope="module")
def report():
    return Q.run_report(seeds=3)


@pytest.fixture(scope="module")
def summary(report):
    return Q.summarize(report)


def test_fixture_clips_are_valid_requests():
    for clip in json.loads(Q.CLIPS_PATH.read_text())["clips"]:
        Q.GenerateRequest.model_validate(Q.build_request(clip, "none", 0.5, 0))


def test_every_configuration_is_reported(report):
    clips = json.loads(Q.CLIPS_PATH.read_text())["clips"]
    assert len(report["rows"]) == len(clips) * len(Q.MODES) * len(Q.AMOUNTS) * len(Q.ENGINES)


def test_copy_baseline_is_identical_to_source(report):
    for row in report["rows"]:
        if row["engine"] != "copy":
            continue
        m = row["metrics"]
        assert m["changed_share"] == 0
        for key in ("onset_js", "velocity_mean_delta", "velocity_std_delta", "duration_mean_delta"):
            assert m[key] == 0
        assert m["density_ratio"] == 1


def test_markov_and_random_make_the_same_number_of_edits(report):
    # Same budget and rules: the baselines differ in which edits they choose, not in how many.
    for row in report["rows"]:
        if row["engine"] == "markov":
            twin = next(r for r in report["rows"] if r["engine"] == "random" and r["clip"] == row["clip"]
                        and r["preserve"] == row["preserve"] and r["amount"] == row["amount"])
            assert row["metrics"]["changed_share"] == twin["metrics"]["changed_share"]


def test_chosen_pitches_always_in_key(report):
    values = [r["metrics"]["chosen_in_key"] for r in report["rows"] if r["engine"] != "copy"]
    assert [v for v in values if v is not None] and all(v == 1.0 for v in values if v is not None)


def test_random_baseline_follows_contract_rules():
    # candidate_notes runs check_valid on every candidate; this exercises the random engine directly.
    clip = json.loads(Q.CLIPS_PATH.read_text())["clips"][2]
    for preserve in Q.MODES:
        for seed in range(20):
            body = Q.build_request(clip, preserve, 1.0, seed)
            Q.candidate_notes("random", body, seed)


def test_paired_verdict():
    assert Q.paired_verdict([-1.0, -1.1, -0.9, -1.0])[2] == "yes"
    assert Q.paired_verdict([1.0, 1.1, 0.9, 1.0])[2] == "no"
    assert Q.paired_verdict([-1.0, 1.0, -1.0, 1.0])[2] == "no clear difference"
    assert Q.paired_verdict([0.0, 0.0])[2] == "tie"


def test_markdown_lists_every_mode(report, summary):
    markdown = Q.to_markdown(report, summary)
    for preserve in Q.MODES:
        assert Q.MODE_LABELS[preserve] in markdown


def test_js_distance_bounds():
    assert Q.js_distance([1, 0], [1, 0]) == 0
    assert Q.js_distance([1, 0], [0, 1]) == pytest.approx(1.0)
    assert Q.js_distance([0, 0], [0, 0]) == 0


def _paired(clip, preserve, metric, seeds):
    differences = []
    for amount in Q.AMOUNTS:
        for seed in range(seeds):
            body = Q.build_request(clip, preserve, amount, seed)
            source = Q.candidate_notes("copy", body, seed)
            values = []
            for engine in ("markov", "random"):
                notes = Q.candidate_notes(engine, body, seed)
                removed = len(source) - sum(n["origin"] != "generated" for n in notes)
                values.append(Q.measure(source, notes, removed, clip)[metric])
            differences.append(values[0] - values[1])
    return Q.paired_verdict(differences)


@pytest.mark.parametrize("clips_file, name", [
    ("clips.json", "drum-groove"),
    ("clips.json", "funk-riff"),
    ("holdout_clips.json", "ghost-groove"),
    ("holdout_clips.json", "accent-arpeggio"),
])
def test_velocity_edits_keep_accents(clips_file, name):
    # markov-notes 1.0.0 flattened accents: its velocity spread drifted further from the
    # source than random's on these clips. 1.1.0 must stay significantly closer.
    clip = next(c for c in json.loads((Q.HERE / "quality" / clips_file).read_text())["clips"] if c["name"] == name)
    difference, half_width, verdict = _paired(clip, "both", "velocity_std_delta", seeds=40)
    assert verdict == "yes", (difference, half_width)


def _clip(clips_file, name):
    return next(c for c in json.loads((Q.HERE / "quality" / clips_file).read_text())["clips"] if c["name"] == name)


@pytest.mark.parametrize("clips_file, name, preserve", [
    ("holdout_clips.json", "accent-arpeggio", "rhythm"),
    ("holdout_clips_2.json", "pentatonic-riff", "rhythm"),
    ("holdout_clips_2.json", "pentatonic-riff", "none"),
])
def test_repitches_keep_the_pitch_class_mix(clips_file, name, preserve):
    # markov-notes 1.1.0 was no better, or worse, than random at keeping the clip's pitch-class
    # mix here; 1.2.0 must stay significantly closer (contract section 14.4). The walking bass
    # isn't guarded: it uses every scale degree about equally, so 1.2.0 is only neutral there.
    difference, half_width, verdict = _paired(_clip(clips_file, name), preserve, "pitch_class_js", seeds=40)
    assert verdict == "yes", (difference, half_width)


@pytest.mark.parametrize("clips_file, name", [
    ("holdout_clips.json", "ghost-groove"),
    ("clips.json", "funk-riff"),
])
def test_added_notes_follow_the_clip_rhythm(clips_file, name):
    # markov-notes 1.2.0 placed onsets no better than random on these clips in free variation;
    # 1.3.0 weights positions by how often the clip uses them and must be significantly closer
    # (contract section 14.5).
    difference, half_width, verdict = _paired(_clip(clips_file, name), "none", "onset_js", seeds=40)
    assert verdict == "yes", (difference, half_width)


@pytest.mark.parametrize("clips_file, name", [
    ("holdout_clips_4.json", "house-beat"),
    ("clips.json", "lead-melody"),
])
def test_rhythm_variation_lands_on_the_clip_rhythm(clips_file, name, monkeypatch):
    # D25 (markov-notes 1.4.0): rhythm-variation shifts move to the nearest position the clip
    # uses. Onset positions must end up significantly closer to the source than with the
    # previous ±1-grid-step shifts, measured on the same engine with D25 switched off.
    clip = _clip(clips_file, name)

    def onset_distances():
        values = []
        for amount in Q.AMOUNTS:
            for seed in range(40):
                body = Q.build_request(clip, "pitches", amount, seed)
                source = Q.candidate_notes("copy", body, seed)
                notes = Q.candidate_notes("markov", body, seed)
                values.append(Q.measure(source, notes, 0, clip)["onset_js"])
        return values

    with_rule = onset_distances()
    monkeypatch.setattr(Q.variation.VariationEngine, "_nearest_used_target", lambda self, n: None)
    without_rule = onset_distances()
    difference, half_width, verdict = Q.paired_verdict([a - b for a, b in zip(with_rule, without_rule)])
    assert verdict == "yes", (difference, half_width)
