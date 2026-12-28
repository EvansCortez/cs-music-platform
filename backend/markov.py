"""Markov-chain rhythm generator for the 4-track x 16-step pattern grid.

This is a small statistical model, not a trained neural network. For each
track it counts how often a step is on or off given two pieces of context:

* whether the previous step was on (first-order Markov state), and
* the step's position within its beat (step % 4), so downbeats and
  off-beats keep their character.

Those counts come from the grid the user supplies, blended with a small
style-specific prior so sparse rows still produce musical results. The loop
is treated as circular: step 15 leads back into step 0.
"""

from random import Random
from typing import Dict, List, Optional, Sequence, Tuple

TRACKS = 4
STEPS = 16
BEAT_LENGTH = 4

Grid = List[List[int]]
Context = Tuple[int, int]  # (previous step state, position within beat)

# Hand-written starting patterns per style. Used as the training data when
# the user's grid is empty and as a weak prior otherwise.
STYLE_SEEDS: Dict[str, List[List[int]]] = {
    "balanced": [
        [0, 3, 5, 7, 10, 12, 14],
        [0, 4, 8, 12],
        [0, 6, 8, 14],
        [0, 4, 8, 12],
    ],
    "melodic": [
        [0, 2, 4, 7, 9, 11, 14, 15],
        [0, 5, 8, 13],
        [0, 8],
        [0, 8, 12],
    ],
    "beat": [
        [3, 7, 11, 15],
        [4, 12],
        [0, 3, 6, 8, 11, 14],
        [0, 2, 4, 6, 8, 10, 12, 14],
    ],
    "ambient": [
        [1, 6, 10, 15],
        [0, 7, 12],
        [0, 12],
        [4, 12],
    ],
}

# Pseudo-count weight given to the style prior relative to one observed
# transition in the user's grid.
PRIOR_WEIGHT = 0.5

MODEL_NAME = "markov-chain-v1"
SEEDED_MODEL_NAME = "markov-chain-v1/style-seed"


def validate_grid(grid: object) -> Grid:
    """Return the grid if it is exactly 4 rows of 16 binary ints, else raise ValueError."""
    if not isinstance(grid, list):
        raise ValueError("grid must be a list of 4 tracks")
    if len(grid) != TRACKS:
        raise ValueError(f"grid must have exactly {TRACKS} tracks, got {len(grid)}")

    for row_index, row in enumerate(grid):
        if not isinstance(row, list):
            raise ValueError(f"track {row_index} must be a list of {STEPS} steps")
        if len(row) != STEPS:
            raise ValueError(f"track {row_index} must have exactly {STEPS} steps, got {len(row)}")
        for step_index, value in enumerate(row):
            # bool is a subclass of int, so check the exact type.
            if type(value) is not int or value not in (0, 1):
                raise ValueError(
                    f"track {row_index} step {step_index} must be 0 or 1, got {value!r}"
                )

    return grid


def is_empty(grid: Optional[Sequence[Sequence[int]]]) -> bool:
    return grid is None or not any(any(row) for row in grid)


def style_seed_grid(style: str) -> Grid:
    grid = [[0] * STEPS for _ in range(TRACKS)]
    for row_index, steps in enumerate(STYLE_SEEDS[style]):
        for step in steps:
            grid[row_index][step] = 1
    return grid


def count_transitions(row: Sequence[int], weight: float = 1.0) -> Dict[Context, List[float]]:
    """Count [off, on] outcomes for each (previous state, beat position) context."""
    counts: Dict[Context, List[float]] = {}
    for step in range(STEPS):
        context = (row[step - 1], step % BEAT_LENGTH)  # row[-1] wraps the loop
        counts.setdefault(context, [0.0, 0.0])[row[step]] += weight
    return counts


def build_transition_table(
    row: Sequence[int], prior_row: Sequence[int], prior_weight: float = PRIOR_WEIGHT
) -> Dict[Context, float]:
    """Return P(step is on | context) for every context, blending row and prior counts."""
    observed = count_transitions(row)
    prior = count_transitions(prior_row, prior_weight)

    # Overall hit rate of the track. Contexts with little evidence back off to
    # this instead of 50/50, so a sparse or silent track stays sparse.
    total_hits = sum(row) + prior_weight * sum(prior_row)
    base_rate = (total_hits + 0.5) / (STEPS * (1 + prior_weight) + 1)

    table: Dict[Context, float] = {}
    for previous in (0, 1):
        for position in range(BEAT_LENGTH):
            context = (previous, position)
            off, on = observed.get(context, [0.0, 0.0])
            prior_off, prior_on = prior.get(context, [0.0, 0.0])
            # One pseudo-count split by the base rate keeps every context defined
            # and never fully certain.
            off += prior_off + (1 - base_rate)
            on += prior_on + base_rate
            table[context] = on / (off + on)
    return table


def sample_row(table: Dict[Context, float], start_state: int, rng: Random) -> List[int]:
    row: List[int] = []
    previous = start_state
    for step in range(STEPS):
        state = 1 if rng.random() < table[(previous, step % BEAT_LENGTH)] else 0
        row.append(state)
        previous = state
    return row


def most_likely_step(table: Dict[Context, float], source: Sequence[int]) -> int:
    """Pick the step whose context most favours a hit, preferring steps already on in the source."""
    return max(
        range(STEPS),
        key=lambda step: (table[(source[step - 1], step % BEAT_LENGTH)], source[step], -step),
    )


def generate(
    style: str, grid: Optional[Grid] = None, rng: Optional[Random] = None
) -> Tuple[Grid, str]:
    """Generate a new 4x16 grid and return it with the model name used.

    An empty or missing grid falls back to training on the style's seed pattern.
    """
    rng = rng or Random()
    seed = style_seed_grid(style)

    if is_empty(grid):
        source, model_name = seed, SEEDED_MODEL_NAME
    else:
        source, model_name = validate_grid(grid), MODEL_NAME

    generated: Grid = []
    for row, prior_row in zip(source, seed):
        table = build_transition_table(row, prior_row)
        new_row = sample_row(table, start_state=row[-1], rng=rng)
        # A track that had hits in the source should not fall silent.
        if any(row) and not any(new_row):
            new_row[most_likely_step(table, row)] = 1
        generated.append(new_row)

    return generated, model_name
