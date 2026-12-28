"""Quality report for single-clip variation (contract section 14, plan step 6).

Compares markov-notes with two baselines on the hand-written clips in quality/clips.json:

* copy:   the source clip unchanged (distance 0 on every similarity metric);
* random: the same engine with every learned choice replaced by a uniform one. It
          makes the same kinds of edit, within the same budget, preserve rules,
          locks, key and constraints, but learns nothing from the clip.

So the gap between markov-notes and random measures what the learned statistics
contribute. Usage, from backend/:

    python quality_report.py                      # markdown report on stdout
    python quality_report.py --out quality/report.md --json quality/report.json
"""

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Dict, List, Optional

import v2_generate
import variation
from v2_schema import GenerateRequest

HERE = Path(__file__).resolve().parent
CLIPS_PATH = HERE / "quality" / "clips.json"

MODES = ["pitches", "rhythm", "none"]  # rhythm variation, melodic variation, free variation
MODE_LABELS = {"pitches": "rhythm variation (preserve: pitches)",
               "rhythm": "melodic variation (preserve: rhythm)",
               "none": "free variation (preserve: none)"}
AMOUNTS = [0.25, 0.5, 1.0]
ENGINES = ["copy", "markov", "random"]

# (key, label, kind). kind "distance": 0 is identical to the source, lower is closer.
# kind "ratio": 1 is identical to the source. kind "share": reported as-is.
METRICS = [
    ("changed_share", "share of notes edited", "share"),
    ("onset_js", "onset-position distance (JS)", "distance"),
    ("density_ratio", "note-count ratio", "ratio"),
    ("velocity_mean_delta", "velocity mean change", "distance"),
    ("velocity_std_delta", "velocity spread change", "distance"),
    ("duration_mean_delta", "duration mean change (relative)", "distance"),
    ("pitch_class_js", "pitch-class distance (JS)", "distance"),
    ("stepwise_delta", "stepwise-motion share change", "distance"),
    ("range_ratio", "pitch-range ratio", "ratio"),
    ("chosen_in_key", "chosen pitches in key", "share"),
    ("new_stacked_onsets", "new stacked onsets (lead/bass)", "distance"),
]
METRIC_KIND = {key: kind for key, _, kind in METRICS}
SCALE_STEPS = variation.SCALES


class RandomBaseline(variation.VariationEngine):
    """Same operations, budget and rules as markov-notes; every learned weighting made uniform."""

    def _onset_probability(self, step, occupancy):
        return 1.0

    def _target_velocity(self, start, pitch):
        return 1 + variation._uniform_index(self.rng, 127)

    def _revelocity(self, n):
        sign = -1 if self.rng.random() < 0.5 else 1
        velocity = min(127, max(1, n.velocity + sign * (1 + variation._uniform_index(self.rng, 16))))
        if velocity == n.velocity:
            return False
        n.velocity = velocity
        return True

    def _resize(self, n):
        self.duration_counts = {}
        return super()._resize(n)

    def _add(self):
        self.typical_steps = 1 + variation._uniform_index(self.rng, 4)
        return super()._add()

    def _choose_pitch(self, start, duration, exclude):
        if self.role == "drums":
            candidates = sorted({n.original[0] for n in self.notes if n.original})
        else:
            candidates = [p for p in range(self.low, self.high + 1)
                          if p % 12 in self.pitch_classes and (exclude is None or p != exclude.pitch)]
        candidates = [p for p in candidates if self._fits(p, start, duration, ignore=exclude)]
        if not candidates:
            return None
        return candidates[variation._uniform_index(self.rng, len(candidates))]


# --- running ------------------------------------------------------------------------


def build_request(clip: dict, preserve: str, amount: float, seed: int) -> dict:
    notes = [{"id": f"n{i}", "pitch": p, "startTick": s, "durationTicks": d, "velocity": v}
             for i, (p, s, d, v) in enumerate(clip["notes"])]
    return {
        "mode": "variation",
        "seed": seed,
        "key": clip["key"],
        "tracks": [{"id": "t", "role": clip["role"]}],
        "clips": [{"id": "c", "trackId": "t", "startTick": 0, "lengthTicks": clip["lengthTicks"], "notes": notes}],
        "targetClipIds": ["c"],
        "options": {"amount": amount, "preserve": preserve, "quantizeTicks": 120},
    }


def candidate_notes(engine: str, body: dict, seed: int) -> List[dict]:
    source = [{"pitch": n["pitch"], "start": n["startTick"], "duration": n["durationTicks"],
               "velocity": n["velocity"], "origin": "source", "changed": []} for n in body["clips"][0]["notes"]]
    if engine == "copy":
        return source
    cls = variation.VariationEngine if engine == "markov" else RandomBaseline
    result = cls(GenerateRequest.model_validate(body), seed).run()
    notes = [{"pitch": n["pitch"], "start": n["start_tick"], "duration": n["duration_ticks"],
              "velocity": n["velocity"], "origin": n["origin"], "changed": n.get("changed", [])}
             for n in result.notes]
    check_valid(notes, body, len(result.removed_note_ids))
    return notes


def check_valid(notes: List[dict], body: dict, removed: int):
    """Guard that every engine, the random baseline included, stays within the contract's rules."""
    length = body["clips"][0]["lengthTicks"]
    by_pitch: Dict[int, List[dict]] = {}
    for n in notes:
        assert 0 <= n["start"] and n["start"] + n["duration"] <= length, "note outside clip"
        by_pitch.setdefault(n["pitch"], []).append(n)
    for same in by_pitch.values():
        same.sort(key=lambda n: n["start"])
        for a, b in zip(same, same[1:]):
            assert b["start"] >= a["start"] + a["duration"], "same-pitch overlap"
    unlocked = len(body["clips"][0]["notes"])
    edits = sum(n["origin"] != "source" for n in notes) + removed
    assert edits <= variation.edit_budget(body["options"]["amount"], unlocked), "budget exceeded"


# --- metrics ------------------------------------------------------------------------


def js_distance(p: List[float], q: List[float]) -> float:
    """Jensen-Shannon distance (base 2, 0..1) between two count histograms."""
    sp, sq = sum(p), sum(q)
    if sp == 0 and sq == 0:
        return 0.0
    if sp == 0 or sq == 0:
        return 1.0
    p = [x / sp for x in p]
    q = [x / sq for x in q]
    m = [(a + b) / 2 for a, b in zip(p, q)]

    def kl(a, b):
        return sum(x * math.log2(x / y) for x, y in zip(a, b) if x > 0)

    return math.sqrt(max(0.0, (kl(p, m) + kl(q, m)) / 2))


def onset_histogram(notes):
    bins = [0.0] * 16
    for n in notes:
        bins[min(15, (n["start"] % 1920) // 120)] += 1
    return bins


def pitch_class_histogram(notes):
    bins = [0.0] * 12
    for n in notes:
        bins[n["pitch"] % 12] += 1
    return bins


def top_line(notes):
    highest: Dict[int, int] = {}
    for n in notes:
        highest[n["start"]] = max(highest.get(n["start"], -1), n["pitch"])
    return [highest[start] for start in sorted(highest)]


def stepwise_share(notes) -> Optional[float]:
    line = top_line(notes)
    intervals = [abs(b - a) for a, b in zip(line, line[1:])]
    return sum(1 for i in intervals if 1 <= i <= 2) / len(intervals) if intervals else None


def pitch_range(notes) -> int:
    return max(n["pitch"] for n in notes) - min(n["pitch"] for n in notes) if notes else 0


def stacked_onsets(notes) -> int:
    """Notes beyond the first at each start tick: chords, in a part that should be one line."""
    counts: Dict[int, int] = {}
    for n in notes:
        counts[n["start"]] = counts.get(n["start"], 0) + 1
    return sum(c - 1 for c in counts.values())


def key_classes(key) -> Optional[set]:
    if key is None:
        return None
    tonic = variation.TONICS.index(key["tonic"])
    return {(tonic + step) % 12 for step in SCALE_STEPS[key["scale"]]}


def measure(source: List[dict], candidate: List[dict], removed: int, clip: dict) -> Dict[str, Optional[float]]:
    melodic = clip["role"] != "drums"
    edits = sum(n["origin"] != "source" for n in candidate) + removed
    velocities = ([n["velocity"] for n in source], [n["velocity"] for n in candidate])
    durations = ([n["duration"] for n in source], [n["duration"] for n in candidate])
    result: Dict[str, Optional[float]] = {
        "changed_share": edits / len(source),
        "onset_js": js_distance(onset_histogram(source), onset_histogram(candidate)),
        "density_ratio": len(candidate) / len(source),
        "velocity_mean_delta": abs(statistics.mean(velocities[1]) - statistics.mean(velocities[0])),
        "velocity_std_delta": abs(statistics.pstdev(velocities[1]) - statistics.pstdev(velocities[0])),
        "duration_mean_delta": abs(statistics.mean(durations[1]) - statistics.mean(durations[0]))
        / statistics.mean(durations[0]),
        "pitch_class_js": None, "stepwise_delta": None, "range_ratio": None, "chosen_in_key": None,
        "new_stacked_onsets": None,
    }
    if clip["role"] in ("lead", "bass"):
        result["new_stacked_onsets"] = max(0, stacked_onsets(candidate) - stacked_onsets(source))
    if melodic:
        result["pitch_class_js"] = js_distance(pitch_class_histogram(source), pitch_class_histogram(candidate))
        s_step, c_step = stepwise_share(source), stepwise_share(candidate)
        if s_step is not None and c_step is not None:
            result["stepwise_delta"] = abs(c_step - s_step)
        if pitch_range(source):
            result["range_ratio"] = pitch_range(candidate) / pitch_range(source)
        classes = key_classes(clip["key"])
        chosen = [n for n in candidate if n["origin"] == "generated" or "pitch" in n["changed"]]
        if classes is not None and chosen:
            result["chosen_in_key"] = sum(n["pitch"] % 12 in classes for n in chosen) / len(chosen)
    return result


# --- aggregation and output -----------------------------------------------------------


def mean_or_none(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def closeness(key: str, value: float) -> float:
    return abs(value - 1.0) if METRIC_KIND[key] == "ratio" else value


def run_report(seeds: int, clips_path: Path = CLIPS_PATH) -> dict:
    clips = json.loads(clips_path.read_text())["clips"]
    rows = []
    # Paired differences, closeness(markov) - closeness(random), per (preserve, metric). Both engines see
    # the same clip, amount and seed, so pairing removes most of the clip-to-clip variation.
    paired: Dict[str, List[float]] = {}
    for clip in clips:
        for preserve in MODES:
            for amount in AMOUNTS:
                samples = {engine: [] for engine in ENGINES}
                for seed in range(seeds):
                    body = build_request(clip, preserve, amount, seed)
                    source = candidate_notes("copy", body, seed)
                    for engine in ENGINES:
                        notes = candidate_notes(engine, body, seed)
                        removed = len(source) - sum(n["origin"] != "generated" for n in notes)
                        samples[engine].append(measure(source, notes, removed, clip))
                for markov_sample, random_sample in zip(samples["markov"], samples["random"]):
                    for key, _, kind in METRICS:
                        m, r = markov_sample[key], random_sample[key]
                        if kind != "share" and m is not None and r is not None:
                            difference = closeness(key, m) - closeness(key, r)
                            paired.setdefault(f"{preserve}/{key}", []).append(difference)
                            paired.setdefault(f"{clip['name']}/{preserve}/{key}", []).append(difference)
                for engine in ENGINES:
                    rows.append({
                        "clip": clip["name"], "role": clip["role"], "preserve": preserve, "amount": amount,
                        "engine": engine,
                        "metrics": {key: mean_or_none([s[key] for s in samples[engine]]) for key, _, _ in METRICS},
                    })
    return {"seeds": seeds, "model": f"{v2_generate.MODEL.id} {v2_generate.MODEL.version}",
            "clips_file": clips_path.relative_to(HERE).as_posix(), "rows": rows, "paired": paired}


def paired_verdict(differences: List[float]):
    """Mean of closeness(markov) - closeness(random), its 95% interval, and a verdict.

    Negative means markov-notes stays closer to the source. "yes"/"no" only when the
    interval excludes 0; otherwise "no clear difference".
    """
    if not differences:
        return None, None, None
    mean = statistics.mean(differences)
    if len(differences) < 2 or all(d == 0 for d in differences):
        return mean, 0.0, "tie"
    half_width = 1.96 * statistics.stdev(differences) / math.sqrt(len(differences))
    if mean + half_width < 0:
        verdict = "yes"
    elif mean - half_width > 0:
        verdict = "no"
    else:
        verdict = "no clear difference"
    return mean, half_width, verdict


def summarize(report: dict) -> List[dict]:
    """Per mode and metric: mean over clips and amounts, and whether markov is closer to the source than random."""
    summary = []
    for preserve in MODES:
        for key, label, kind in METRICS:
            values = {}
            for engine in ENGINES:
                values[engine] = mean_or_none([r["metrics"][key] for r in report["rows"]
                                               if r["preserve"] == preserve and r["engine"] == engine])
            difference, half_width, closer = paired_verdict(report["paired"].get(f"{preserve}/{key}", []))
            summary.append({"preserve": preserve, "metric": key, "label": label, "kind": kind,
                            "values": values, "paired_difference": difference, "ci95_half_width": half_width,
                            "markov_closer_than_random": closer})
    return summary


def fmt(value: Optional[float], kind: str) -> str:
    if value is None:
        return "n/a"
    if kind == "share":
        return f"{value:.0%}"
    return f"{value:.3f}"


def to_markdown(report: dict, summary: List[dict]) -> str:
    lines = [
        f"# {report['model']} quality report",
        "",
        f"Generated by `python quality_report.py` over {report['seeds']} seeds per configuration: "
        f"{len({r['clip'] for r in report['rows']})} clips in `{report['clips_file']}` × 3 preserve modes "
        f"× amounts {', '.join(str(a) for a in AMOUNTS)}. Values are means over clips, amounts and seeds.",
        "",
        "Distances are 0 for an identical clip; ratios are 1 for an identical clip. "
        "**markov − random** is the mean paired difference in closeness to the source (negative: markov-notes "
        "is closer), with its 95% interval. **closer?** is \"yes\" or \"no\" only when that interval excludes 0. "
        "Melodic metrics (pitch-class, stepwise, range, in-key) skip drum clips. "
        "New stacked onsets counts notes moved or added onto a start another note already has, "
        "on lead and bass clips only.",
    ]
    for preserve in MODES:
        lines += ["", f"## {MODE_LABELS[preserve]}", "", "| metric | copy | markov-notes | random | markov − random | closer? |",
                  "|---|---|---|---|---|---|"]
        for item in summary:
            if item["preserve"] != preserve:
                continue
            v, kind = item["values"], item["kind"]
            if all(v[e] is None for e in ENGINES):
                continue
            if item["paired_difference"] is None:
                difference = "—"
            else:
                difference = f"{item['paired_difference']:+.3f} ± {item['ci95_half_width']:.3f}"
            lines.append(f"| {item['label']} | {fmt(v['copy'], kind)} | {fmt(v['markov'], kind)} | "
                         f"{fmt(v['random'], kind)} | {difference} | {item['markov_closer_than_random'] or '—'} |")

    lines += ["", "## Share of notes edited, by amount (markov-notes)", "",
              "| preserve | " + " | ".join(f"amount {a}" for a in AMOUNTS) + " |",
              "|---|" + "---|" * len(AMOUNTS)]
    for preserve in MODES:
        cells = []
        for amount in AMOUNTS:
            cells.append(fmt(mean_or_none([r["metrics"]["changed_share"] for r in report["rows"]
                                           if r["preserve"] == preserve and r["engine"] == "markov"
                                           and r["amount"] == amount]), "share"))
        lines.append(f"| {preserve} | " + " | ".join(cells) + " |")

    lines += ["", "## Where markov-notes is significantly worse than random, per clip", "",
              "Paired over all amounts and seeds for one clip and preserve mode. "
              "Positive differences mean markov-notes is further from the source. "
              "This section makes about 100 comparisons at 95%, so around 5 false positives are expected by "
              "chance: treat very small differences here as possibly noise.", ""]
    worse = []
    clips = sorted({r["clip"] for r in report["rows"]}, key=[r["clip"] for r in report["rows"]].index)
    for clip in clips:
        for preserve in MODES:
            for key, label, kind in METRICS:
                if kind == "share":
                    continue
                difference, half_width, verdict = paired_verdict(report["paired"].get(f"{clip}/{preserve}/{key}", []))
                if verdict == "no":
                    worse.append(f"| {clip} | {preserve} | {label} | {difference:+.3f} ± {half_width:.3f} |")
    if worse:
        lines += ["| clip | preserve | metric | markov − random |", "|---|---|---|---|"] + worse
    else:
        lines.append("None.")

    lines += ["", "## Per clip at amount 0.5 (markov-notes / random)", "",
              "| clip | preserve | onset JS | pitch-class JS | stepwise Δ | velocity mean Δ |", "|---|---|---|---|---|---|"]
    for row in report["rows"]:
        if row["amount"] != 0.5 or row["engine"] != "markov":
            continue
        other = next(r for r in report["rows"] if r["clip"] == row["clip"] and r["preserve"] == row["preserve"]
                     and r["amount"] == 0.5 and r["engine"] == "random")
        cells = [f"{fmt(row['metrics'][k], 'distance')} / {fmt(other['metrics'][k], 'distance')}"
                 for k in ("onset_js", "pitch_class_js", "stepwise_delta", "velocity_mean_delta")]
        lines.append(f"| {row['clip']} | {row['preserve']} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, default=100, help="seeds per configuration (default 100)")
    parser.add_argument("--clips", type=Path, default=CLIPS_PATH,
                        help="clip file (default quality/clips.json; quality/holdout_clips.json holds clips never used for tuning)")
    parser.add_argument("--out", type=Path, help="write the markdown report here instead of stdout")
    parser.add_argument("--json", type=Path, help="also write raw per-configuration results as JSON")
    args = parser.parse_args(argv)

    report = run_report(args.seeds, args.clips.resolve())
    summary = summarize(report)
    markdown = to_markdown(report, summary)
    if args.out:
        args.out.write_text(markdown)
    else:
        sys.stdout.write(markdown)
    if args.json:
        raw = {key: value for key, value in report.items() if key != "paired"}
        args.json.write_text(json.dumps({**raw, "summary": summary}, indent=1) + "\n")


if __name__ == "__main__":
    main()
