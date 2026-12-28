"""Single-clip variation engine for POST /v2/generate (markov-notes 1.4.0).

Implements section 7 of docs/AI_GENERATION_CONTRACT_V2.md. This is a Markov-chain
model, not a neural network. Everything it learns comes from the target clip's
own notes plus the built-in style priors in markov.py:

* rhythm-variation shifts: to the nearest position (within one beat) where the clip
  already has a note, falling back to ±1 grid step (decision D25, 1.4). On lead and bass
  tracks the position must not already have another note starting there;
* onsets: a chain over grid steps of `quantizeTicks`, conditioned on whether the
  previous step had an onset and on the step's position within the beat (the v1
  rhythm model, generalized to any clip length and grid), weighted by how often the
  clip has onsets at each position in the bar;
* pitch: counts of intervals between consecutive notes, weighted by how often the clip
  uses each pitch class, so repitched and added notes keep the clip's pitch mix;
* velocity: the clip's own values for the same position in the bar and pitch, then the
  same position in the beat and pitch (on drums, the same instrument), falling back to
  the beat position, so accents are kept;
* duration: the clip's own values, by position within the beat.

Those statistics only choose *where* and *how* an allowed edit is applied. Which
edits are allowed, and how many, is fixed by the budget and preserve rules.

Determinism: all randomness comes from one `random.Random` seeded from
SHA-256(seed, clip id), and only `rng.random()` is used, which is stable across
Python versions. Nothing iterates over a set or hashes a string with `hash()`.
"""

import hashlib
import math
from bisect import bisect_left, insort
from dataclasses import dataclass, field
from fractions import Fraction
from random import Random
from typing import Dict, List, Optional, Sequence, Tuple

from markov import STYLE_SEEDS
from v2_schema import GENERATED_ID_PREFIX, MAX_NOTES_PER_CLIP, PPQ, GenerateRequest

MAX_VELOCITY_CHANGE = 16
PITCH_RANGE_MARGIN = 5
PRIOR_WEIGHT = 0.5
UNUSED_PITCH_CLASS_WEIGHT = 0.25  # relative to one source note of a pitch class
UNUSED_BAR_POSITION_WEIGHT = 0.25  # relative to one source onset at a position in the bar
EXTRA_VELOCITY_CHANCE = 0.25

SCALES = {"major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10)}
TONICS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# Which v1 style-seed row stands in for each track role.
ROLE_PRIOR_ROW = {"lead": 0, "other": 0, "pad": 1, "chords": 1, "bass": 2, "drums": 3}

# Relative weights for choosing the next operation, per preserve mode (section 7.2).
OPERATION_WEIGHTS = {
    "none": {"shift": 3.0, "repitch": 3.0, "revelocity": 2.0, "resize": 1.0, "drop": 1.0, "add": 1.5},
    "pitches": {"shift": 3.0, "resize": 1.0, "revelocity": 2.0},
    "rhythm": {"repitch": 3.0, "revelocity": 2.0},
    "both": {"revelocity": 1.0},
}
MODIFY_OPERATIONS = ("shift", "resize", "revelocity", "repitch", "drop")
# Roles played as one line at a time: a D25 shift may not land where another note already starts.
SINGLE_LINE_ROLES = ("lead", "bass")
FIELD_ORDER = ("pitch", "startTick", "durationTicks", "velocity")


def edit_budget(amount: float, unlocked: int) -> int:
    """E = ceil(amount x U), computed exactly so 0.3 x 10 is 3, not 4 (section 7.1)."""
    return math.ceil(Fraction(repr(amount)) * unlocked)


@dataclass
class WorkNote:
    id: str
    pitch: int
    start: int
    duration: int
    velocity: int
    locked: bool = False
    generated: bool = False
    original: Optional[Tuple[int, int, int, int]] = None  # (pitch, start, duration, velocity)

    @property
    def end(self) -> int:
        return self.start + self.duration

    @property
    def order_key(self) -> Tuple[int, int, str]:
        return (self.start, self.pitch, self.id)


@dataclass
class VariationResult:
    notes: List[dict]
    removed_note_ids: List[str]
    warnings: List[str] = field(default_factory=list)


def _weighted_choice(rng: Random, items: Sequence, weights: Sequence[float]):
    total = sum(weights)
    if total <= 0:
        return None
    threshold = rng.random() * total
    running = 0.0
    for item, weight in zip(items, weights):
        running += weight
        if threshold < running:
            return item
    return items[-1]


def _uniform_index(rng: Random, count: int) -> int:
    return min(int(rng.random() * count), count - 1)


def _stream(seed: int, clip_id: str) -> Random:
    digest = hashlib.sha256(f"{seed}|{clip_id}".encode("utf-8")).digest()
    return Random(int.from_bytes(digest[:8], "big"))


class VariationEngine:
    def __init__(self, request: GenerateRequest, seed: int):
        self.request = request
        self.clip = request.clips[0]
        self.role = request.tracks[0].role
        self.options = request.options
        self.q = self.options.quantize_ticks
        self.length = self.clip.length_ticks
        self.preserve = self.options.preserve
        self.rng = _stream(seed, self.clip.id)

        locked_ids = {lock.note_id for lock in self.options.locks}
        source = sorted(self.clip.notes, key=lambda n: (n.start_tick, n.pitch, n.id))
        self.notes: List[WorkNote] = [
            WorkNote(
                id=n.id,
                pitch=n.pitch,
                start=n.start_tick,
                duration=n.duration_ticks,
                velocity=n.velocity,
                locked=n.id in locked_ids,
                original=(n.pitch, n.start_tick, n.duration_ticks, n.velocity),
            )
            for n in source
        ]
        self.source_order = [n.id for n in self.notes]
        self.removed: List[str] = []
        self.touched: Dict[str, bool] = {}
        self.generated_count = 0

        self._learn()
        self._index()

    # --- learned statistics ------------------------------------------------------

    def _learn(self):
        notes = self.notes
        self.steps = max(1, math.ceil(self.length / self.q))
        self.steps_per_beat = max(1, PPQ // self.q)
        self.steps_per_bar = max(1, (4 * PPQ) // self.q)
        # Positions in the bar (exact ticks) where the clip's notes start; rhythm-variation
        # shifts move to the nearest of these (decision D25).
        self.used_bar_positions = sorted({n.start % (4 * PPQ) for n in notes})
        self.bar_onset_counts: Dict[int, int] = {}
        for n in notes:
            position = (n.start // self.q) % self.steps_per_bar
            self.bar_onset_counts[position] = self.bar_onset_counts.get(position, 0) + 1

        pitches = [n.pitch for n in notes]
        self.low = max(0, min(pitches) - PITCH_RANGE_MARGIN) if pitches else 48
        self.high = min(127, max(pitches) + PITCH_RANGE_MARGIN) if pitches else 84
        key = self.request.key
        if key is not None and self.role != "drums":
            tonic = TONICS.index(key.tonic)
            self.pitch_classes = sorted({(tonic + step) % 12 for step in SCALES[key.scale]})
        else:
            self.pitch_classes = sorted({p % 12 for p in pitches})

        self.pitch_class_counts: Dict[int, int] = {}
        for n in notes:
            self.pitch_class_counts[n.pitch % 12] = self.pitch_class_counts.get(n.pitch % 12, 0) + 1

        self.intervals: Dict[int, int] = {}
        for earlier, later in zip(notes, notes[1:]):
            interval = later.pitch - earlier.pitch
            self.intervals[interval] = self.intervals.get(interval, 0) + 1

        self.velocity_by_slot: Dict[int, List[int]] = {}
        self.velocity_by_bar_position_pitch: Dict[Tuple[int, int], List[int]] = {}
        self.velocity_by_slot_pitch: Dict[Tuple[int, int], List[int]] = {}
        self.velocity_by_pitch: Dict[int, List[int]] = {}
        self.pitch_by_slot: Dict[int, Dict[int, int]] = {}
        for n in notes:
            slot = self._beat_slot(n.start)
            self.velocity_by_slot.setdefault(slot, []).append(n.velocity)
            self.velocity_by_bar_position_pitch.setdefault((self._bar_position(n.start), n.pitch), []).append(n.velocity)
            self.velocity_by_slot_pitch.setdefault((slot, n.pitch), []).append(n.velocity)
            self.velocity_by_pitch.setdefault(n.pitch, []).append(n.velocity)
            counts = self.pitch_by_slot.setdefault(slot, {})
            counts[n.pitch] = counts.get(n.pitch, 0) + 1
        self.mean_velocity = round(sum(n.velocity for n in notes) / len(notes)) if notes else 96

        durations = sorted(n.duration for n in notes)
        typical = durations[len(durations) // 2] if durations else self.q
        self.typical_steps = max(1, round(typical / self.q))
        self.duration_counts: Dict[int, int] = {}
        for d in durations:
            self.duration_counts[d] = self.duration_counts.get(d, 0) + 1

        self.onset_table = self._onset_table()

    def _bar_position(self, tick: int) -> int:
        return (tick % (4 * PPQ)) // self.q

    def _beat_slot(self, tick: int) -> int:
        return (tick % PPQ) // self.q if self.q < PPQ else 0

    def _occupancy(self, starts: Sequence[int]) -> List[int]:
        row = [0] * self.steps
        for start in starts:
            row[min(start // self.q, self.steps - 1)] = 1
        return row

    def _prior_row(self) -> List[int]:
        """The style seed for this role, tiled per bar at this grid resolution."""
        seed_row = STYLE_SEEDS[self.request.style][ROLE_PRIOR_ROW[self.role]]
        bar = 4 * PPQ
        starts = []
        for bar_start in range(0, self.length, bar):
            for sixteenth in seed_row:
                tick = bar_start + sixteenth * (PPQ // 4)
                if tick < self.length:
                    starts.append(tick)
        return self._occupancy(starts)

    def _onset_table(self) -> Dict[Tuple[int, int], float]:
        observed = self._occupancy([n.start for n in self.notes])
        prior = self._prior_row()
        counts: Dict[Tuple[int, int], List[float]] = {}
        for row, weight in ((observed, 1.0), (prior, PRIOR_WEIGHT)):
            for step in range(self.steps):
                previous = row[step - 1] if step > 0 else 0
                context = (previous, step % self.steps_per_beat)
                counts.setdefault(context, [0.0, 0.0])[row[step]] += weight
        hits = sum(observed) + PRIOR_WEIGHT * sum(prior)
        base = (hits + 0.5) / (self.steps * (1 + PRIOR_WEIGHT) + 1)
        table = {}
        for previous in (0, 1):
            for position in range(self.steps_per_beat):
                off, on = counts.get((previous, position), [0.0, 0.0])
                table[(previous, position)] = (on + base) / (off + on + 1)
        return table

    def _onset_probability(self, step: int, occupancy: Sequence[int]) -> float:
        """Relative weight for an onset at grid `step`.

        The Markov chain (previous step, position in the beat) times, since 1.3, how often the
        clip itself has onsets at this position in the bar, so added and shifted notes favour
        the clip's own rhythm.
        """
        previous = 1 if step > 0 and occupancy[step - 1] > 0 else 0
        chain = self.onset_table[(previous, step % self.steps_per_beat)]
        bar_count = self.bar_onset_counts.get(step % self.steps_per_bar, 0) + UNUSED_BAR_POSITION_WEIGHT
        return chain * bar_count

    # --- candidate bookkeeping ---------------------------------------------------

    def _index(self):
        self.by_pitch: Dict[int, List[WorkNote]] = {}
        self.order: List[Tuple[int, int, str]] = []
        for n in self.notes:
            self.by_pitch.setdefault(n.pitch, []).append(n)
            insort(self.order, n.order_key)
        self.occupied = [0] * self.steps
        for n in self.notes:
            self.occupied[min(n.start // self.q, self.steps - 1)] += 1
        self.by_id = {n.id: n for n in self.notes}

    def _fits(self, pitch: int, start: int, duration: int, ignore: Optional[WorkNote] = None) -> bool:
        end = start + duration
        if start < 0 or duration <= 0 or end > self.length:
            return False
        for other in self.by_pitch.get(pitch, []):
            if other is not ignore and start < other.end and other.start < end:
                return False
        return True

    def _remove_from_index(self, n: WorkNote):
        self.by_pitch[n.pitch].remove(n)
        del self.order[bisect_left(self.order, n.order_key)]
        self.occupied[min(n.start // self.q, self.steps - 1)] -= 1

    def _add_to_index(self, n: WorkNote):
        self.by_pitch.setdefault(n.pitch, []).append(n)
        insort(self.order, n.order_key)
        self.occupied[min(n.start // self.q, self.steps - 1)] += 1

    def _move(self, n: WorkNote, pitch: int = None, start: int = None, duration: int = None):
        self._remove_from_index(n)
        if pitch is not None:
            n.pitch = pitch
        if start is not None:
            n.start = start
        if duration is not None:
            n.duration = duration
        self._add_to_index(n)

    def _keeps_pitch_sequence(self, n: WorkNote, new_start: int) -> bool:
        """True if moving n to new_start leaves the (startTick, pitch)-ordered pitch list unchanged."""
        old_key, new_key = n.order_key, (new_start, n.pitch, n.id)
        low, high = min(old_key, new_key), max(old_key, new_key)
        i = bisect_left(self.order, low)
        while i < len(self.order) and self.order[i] <= high:
            other = self.order[i]
            if other != old_key and other[1] != n.pitch:
                return False
            i += 1
        return True

    def _neighbour_pitch(self, n: Optional[WorkNote], start: int) -> Optional[int]:
        """Pitch of the nearest other note starting before `start`, else the nearest after it."""
        i = bisect_left(self.order, (start, -1, ""))
        for j in (i - 1, i - 2, i, i + 1):
            if 0 <= j < len(self.order) and (n is None or self.order[j][2] != n.id):
                return self.order[j][1]
        return None

    # --- operations (section 7.2) ------------------------------------------------

    def _nearest_used_target(self, n: WorkNote) -> Optional[int]:
        """D25, rhythm variation: the nearest valid start, within one beat, at a position the clip uses."""
        bar = 4 * PPQ
        candidates = []
        for bar_start in range((n.start - PPQ) // bar * bar, n.start + PPQ + 1, bar):
            for position in self.used_bar_positions:
                start = bar_start + position
                if start == n.start or abs(start - n.start) > PPQ:
                    continue
                if not self._fits(n.pitch, start, n.duration, ignore=n):
                    continue
                if not self._keeps_pitch_sequence(n, start):
                    continue
                if self.role in SINGLE_LINE_ROLES and self._another_note_starts_at(start, n):
                    continue  # don't turn a single-line part into an accidental chord
                candidates.append(start)
        if not candidates:
            return None
        nearest = min(abs(start - n.start) for start in candidates)
        options = sorted(start for start in candidates if abs(start - n.start) == nearest)
        weights = [0.05 + self._onset_probability(min(start // self.q, self.steps - 1), self.occupied) for start in options]
        return _weighted_choice(self.rng, options, weights)

    def _another_note_starts_at(self, start: int, n: WorkNote) -> bool:
        i = bisect_left(self.order, (start, -1, ""))
        while i < len(self.order) and self.order[i][0] == start:
            if self.order[i][2] != n.id:
                return True
            i += 1
        return False

    def _shift(self, n: WorkNote) -> bool:
        if self.preserve == "pitches":
            target = self._nearest_used_target(n)
            if target is not None:
                self._move(n, start=target)
                return True
            # No used position within a beat fits: fall back to a ±1 grid step.
        options, weights = [], []
        for direction in (-1, 1):
            start = n.start + direction * self.q
            if not self._fits(n.pitch, start, n.duration, ignore=n):
                continue
            if self.preserve == "pitches" and not self._keeps_pitch_sequence(n, start):
                continue
            step = min(start // self.q, self.steps - 1)
            options.append(start)
            weights.append(0.05 + self._onset_probability(step, self.occupied))
        start = _weighted_choice(self.rng, options, weights)
        if start is None:
            return False
        self._move(n, start=start)
        return True

    def _resize(self, n: WorkNote) -> bool:
        base = max(1, round(n.duration / self.q))
        options, weights = [], []
        for steps in sorted({max(1, base - 1), base, base + 1, base * 2, max(1, base // 2)}):
            duration = steps * self.q
            if duration == n.duration or not self._fits(n.pitch, n.start, duration, ignore=n):
                continue
            options.append(duration)
            weights.append(1.0 + self.duration_counts.get(duration, 0))
        duration = _weighted_choice(self.rng, options, weights)
        if duration is None:
            return False
        self._move(n, duration=duration)
        return True

    def _target_velocity(self, start: int, pitch: int) -> int:
        """The velocity this note's own group plays at, so accents survive (markov-notes 1.1).

        Most specific first: same position in the bar and pitch (accent patterns repeat
        bar by bar); same position in the beat and pitch (on drums, the same instrument);
        on drums, the same pitch anywhere; then the beat position; then the clip average.
        1.0 used the beat-position average directly, which mixed instruments and accents
        and pulled loud and soft notes toward each other.
        """
        slot = self._beat_slot(start)
        values = self.velocity_by_bar_position_pitch.get((self._bar_position(start), pitch))
        if not values:
            values = self.velocity_by_slot_pitch.get((slot, pitch))
        if not values and self.role == "drums":
            values = self.velocity_by_pitch.get(pitch)
        if not values:
            values = self.velocity_by_slot.get(slot)
        return round(sum(values) / len(values)) if values else self.mean_velocity

    def _revelocity(self, n: WorkNote) -> bool:
        difference = self._target_velocity(n.start, n.pitch) - n.velocity
        if difference == 0:
            sign = -1 if self.rng.random() < 0.5 else 1
            magnitude = 1 + _uniform_index(self.rng, 8)
        else:
            sign = 1 if difference > 0 else -1
            magnitude = min(MAX_VELOCITY_CHANGE, abs(difference) + _uniform_index(self.rng, 5))
        velocity = min(127, max(1, n.velocity + sign * magnitude))
        if velocity == n.velocity:
            return False
        n.velocity = velocity
        return True

    def _choose_pitch(self, start: int, duration: int, exclude: Optional[WorkNote]) -> Optional[int]:
        if self.role == "drums":
            counts = self.pitch_by_slot.get(self._beat_slot(start), {})
            candidates = sorted({n.original[0] for n in self.notes if n.original})
            weights = [1.0 + counts.get(p, 0) for p in candidates]
        else:
            reference = self._neighbour_pitch(exclude, start)
            original = exclude.pitch if exclude is not None else reference
            candidates = [
                p for p in range(self.low, self.high + 1)
                if p % 12 in self.pitch_classes and (exclude is None or p != exclude.pitch)
            ]
            weights = []
            for p in candidates:
                interval_count = self.intervals.get(p - reference, 0) if reference is not None else 0
                distance = abs(p - original) if original is not None else 0
                # 1.2: prefer the pitch classes the clip actually uses, in proportion to how often.
                pitch_class_weight = self.pitch_class_counts.get(p % 12, 0) + UNUSED_PITCH_CLASS_WEIGHT
                weights.append((1.0 + 2.0 * interval_count) * pitch_class_weight / (1.0 + distance))
        pairs = [(p, w) for p, w in zip(candidates, weights) if self._fits(p, start, duration, ignore=exclude)]
        if not pairs:
            return None
        return _weighted_choice(self.rng, [p for p, _ in pairs], [w for _, w in pairs])

    def _repitch(self, n: WorkNote) -> bool:
        if self.role == "drums":
            return False
        pitch = self._choose_pitch(n.start, n.duration, exclude=n)
        if pitch is None:
            return False
        self._move(n, pitch=pitch)
        return True

    def _drop(self, n: WorkNote) -> bool:
        self._remove_from_index(n)
        self.notes.remove(n)
        del self.by_id[n.id]
        self.removed.append(n.id)
        return True

    def _add(self) -> bool:
        if len(self.notes) >= MAX_NOTES_PER_CLIP:
            return False
        steps, weights = [], []
        for step in range(self.steps):
            if self.occupied[step] == 0 and step * self.q + self.q <= self.length:
                steps.append(step)
                weights.append(self._onset_probability(step, self.occupied))
        step = _weighted_choice(self.rng, steps, weights)
        if step is None:
            return False
        start = step * self.q
        duration = min(self.typical_steps, (self.length - start) // self.q) * self.q
        pitch = self._choose_pitch(start, duration, exclude=None)
        if pitch is None:
            return False
        self.generated_count += 1
        note = WorkNote(
            # Temporary id; source ids can't use the gen- prefix, so this can't collide.
            # Final gen-N numbering happens in _output_notes.
            id=f"{GENERATED_ID_PREFIX}pending-{self.generated_count}",
            pitch=pitch,
            start=start,
            duration=duration,
            velocity=min(127, max(1, self._target_velocity(start, pitch))),
            generated=True,
        )
        self.notes.append(note)
        self.by_id[note.id] = note
        self._add_to_index(note)
        return True

    # --- driver ------------------------------------------------------------------

    def _allowed_operations(self) -> Dict[str, float]:
        weights = dict(OPERATION_WEIGHTS[self.preserve])
        if self.role == "drums":
            weights.pop("repitch", None)
        return weights

    def run(self) -> VariationResult:
        warnings: List[str] = []
        unlocked = [n.id for n in self.notes if not n.locked]
        budget = edit_budget(self.options.amount, len(unlocked))

        if self.role == "drums" and self.request.key is not None:
            warnings.append("key is ignored on drums tracks")
        if self.role == "drums" and self.preserve == "rhythm":
            warnings.append("preserve 'rhythm' on a drums track allows velocity changes only")
        if not unlocked:
            reason = "the clip has no notes" if not self.notes else "every note is locked"
            warnings.append(f"nothing to vary: {reason}")

        operations = self._allowed_operations()
        untouched = list(unlocked)
        applied, attempts = 0, 0
        while applied < budget and attempts < 8 * budget + 16:
            attempts += 1
            names = [name for name in operations if untouched or name not in MODIFY_OPERATIONS]
            name = _weighted_choice(self.rng, names, [operations[name] for name in names])
            if name is None:
                break
            if name == "add":
                if self._add():
                    applied += 1
                continue

            index = _uniform_index(self.rng, len(untouched))
            n = self.by_id[untouched[index]]
            if getattr(self, f"_{name}")(n):
                applied += 1
                untouched.pop(index)
                if name in ("shift", "resize", "repitch") and "revelocity" in operations:
                    if self.rng.random() < EXTRA_VELOCITY_CHANCE:
                        self._revelocity(n)  # same note: still one modified note, no extra budget

        if applied < budget:
            warnings.append(f"applied {applied} of {budget} budgeted edits; the rest were blocked by the clip's constraints")
        return VariationResult(notes=self._output_notes(), removed_note_ids=self._removed_in_source_order(), warnings=warnings)

    def _output_notes(self) -> List[dict]:
        generated = sorted((n for n in self.notes if n.generated), key=lambda n: (n.start, n.pitch))
        for number, n in enumerate(generated, start=1):
            n.id = f"{GENERATED_ID_PREFIX}{number}"

        output = []
        for n in sorted(self.notes, key=lambda n: (n.start, n.pitch, n.id)):
            item = {
                "id": n.id,
                "pitch": n.pitch,
                "start_tick": n.start,
                "duration_ticks": n.duration,
                "velocity": n.velocity,
            }
            if n.generated:
                item["origin"] = "generated"
            else:
                current = (n.pitch, n.start, n.duration, n.velocity)
                changed = [name for name, old, new in zip(FIELD_ORDER, n.original, current) if old != new]
                item["origin"] = "modified" if changed else "source"
                if changed:
                    item["changed"] = changed
            output.append(item)
        return output

    def _removed_in_source_order(self) -> List[str]:
        removed = set(self.removed)
        return [note_id for note_id in self.source_order if note_id in removed]


def vary(request: GenerateRequest, seed: int) -> VariationResult:
    return VariationEngine(request, seed).run()
