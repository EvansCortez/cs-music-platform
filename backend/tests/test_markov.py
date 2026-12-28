from random import Random

import pytest

import markov

FOUR_ON_THE_FLOOR = [1, 0, 0, 0] * 4


def empty_grid():
    return [[0] * 16 for _ in range(4)]


def assert_valid_grid(grid):
    assert len(grid) == 4
    for row in grid:
        assert len(row) == 16
        assert all(value in (0, 1) for value in row)


def hit_rate(grids, track, steps):
    hits = sum(grid[track][step] for grid in grids for step in steps)
    return hits / (len(grids) * len(steps))


# --- validation -------------------------------------------------------------


def test_validate_accepts_4x16_binary_grid():
    grid = [FOUR_ON_THE_FLOOR[:] for _ in range(4)]
    assert markov.validate_grid(grid) is grid


@pytest.mark.parametrize("track_count", [0, 3, 5])
def test_validate_rejects_wrong_track_count(track_count):
    with pytest.raises(ValueError, match="exactly 4 tracks"):
        markov.validate_grid([[0] * 16 for _ in range(track_count)])


@pytest.mark.parametrize("step_count", [0, 15, 17])
def test_validate_rejects_wrong_step_count(step_count):
    grid = empty_grid()
    grid[2] = [0] * step_count
    with pytest.raises(ValueError, match="track 2 must have exactly 16 steps"):
        markov.validate_grid(grid)


@pytest.mark.parametrize("bad_value", [2, -1, True, False, 1.0, "1", None])
def test_validate_rejects_non_binary_values(bad_value):
    grid = empty_grid()
    grid[1][7] = bad_value
    with pytest.raises(ValueError, match="track 1 step 7 must be 0 or 1"):
        markov.validate_grid(grid)


@pytest.mark.parametrize("bad_grid", [None, "grid", {"0": []}, [[0] * 16, [0] * 16, [0] * 16, "row"]])
def test_validate_rejects_non_list_structures(bad_grid):
    with pytest.raises(ValueError):
        markov.validate_grid(bad_grid)


# --- learned transitions ----------------------------------------------------


def test_transition_table_learns_from_row():
    # prior_weight=0 isolates what is learned from the row itself.
    table = markov.build_transition_table(FOUR_ON_THE_FLOOR, prior_row=[0] * 16, prior_weight=0)

    # Downbeat after silence: always on in the source.
    assert table[(0, 0)] > 0.85
    # The step after a hit, and the remaining off-beats: always off in the source.
    assert table[(1, 1)] < 0.15
    assert table[(0, 2)] < 0.15
    assert table[(0, 3)] < 0.15
    # A context never seen backs off to the row's overall hit rate (4 of 16).
    assert table[(1, 0)] == pytest.approx(4.5 / 17)


def test_style_prior_shifts_probabilities():
    row = FOUR_ON_THE_FLOOR
    without_prior = markov.build_transition_table(row, prior_row=[0] * 16, prior_weight=0)
    with_prior = markov.build_transition_table(row, prior_row=[1] * 16)
    assert with_prior[(1, 1)] > without_prior[(1, 1)]


def test_transition_table_wraps_loop_boundary():
    row = [0] * 16
    row[15] = 1
    counts = markov.count_transitions(row)
    # Step 0 follows step 15, so it is counted in the "previous was on" context.
    assert counts[(1, 0)] == [1.0, 0.0]


def test_generated_pattern_follows_learned_rhythm():
    grid = [FOUR_ON_THE_FLOOR[:] for _ in range(4)]
    rng = Random(1)
    samples = [markov.generate("balanced", grid, rng)[0] for _ in range(300)]

    downbeats = [0, 4, 8, 12]
    offbeats = [s for s in range(16) if s not in downbeats]
    for track in range(4):
        assert hit_rate(samples, track, downbeats) > 0.6
        assert hit_rate(samples, track, offbeats) < 0.25


def test_silent_track_stays_mostly_silent():
    grid = empty_grid()
    grid[0] = FOUR_ON_THE_FLOOR[:]
    rng = Random(2)
    samples = [markov.generate("melodic", grid, rng)[0] for _ in range(300)]
    assert hit_rate(samples, 3, range(16)) < 0.15


def test_active_tracks_are_never_silenced():
    grid = empty_grid()
    grid[0][5] = 1  # a single sparse hit is easy for sampling to drop
    for seed in range(200):
        generated, _ = markov.generate("ambient", grid, Random(seed))
        assert any(generated[0])


def test_generation_is_reproducible_with_seed():
    grid = [FOUR_ON_THE_FLOOR[:] for _ in range(4)]
    first = markov.generate("beat", grid, Random(42))
    second = markov.generate("beat", grid, Random(42))
    assert first == second


def test_generation_does_not_mutate_input():
    grid = [FOUR_ON_THE_FLOOR[:] for _ in range(4)]
    snapshot = [row[:] for row in grid]
    markov.generate("balanced", grid, Random(3))
    assert grid == snapshot


def test_non_empty_grid_reports_markov_model():
    grid = [FOUR_ON_THE_FLOOR[:] for _ in range(4)]
    generated, model_name = markov.generate("balanced", grid, Random(0))
    assert_valid_grid(generated)
    assert model_name == "markov-chain-v1"


# --- empty input ------------------------------------------------------------


@pytest.mark.parametrize("grid", [None, empty_grid()])
@pytest.mark.parametrize("style", sorted(markov.STYLE_SEEDS))
def test_empty_input_uses_style_seed(grid, style):
    generated, model_name = markov.generate(style, grid, Random(0))
    assert_valid_grid(generated)
    assert model_name == "markov-chain-v1/style-seed"
    # Every seed track has hits, so none of the generated tracks may be silent.
    assert all(any(row) for row in generated)


def test_empty_input_reflects_style_character():
    rng = Random(4)
    beat = [markov.generate("beat", None, rng)[0] for _ in range(300)]
    # The "beat" pulse track seed is every even step.
    assert hit_rate(beat, 3, range(0, 16, 2)) > hit_rate(beat, 3, range(1, 16, 2)) + 0.3


def test_empty_input_density_differs_by_style():
    rng = Random(5)
    ambient = [markov.generate("ambient", None, rng)[0] for _ in range(300)]
    melodic = [markov.generate("melodic", None, rng)[0] for _ in range(300)]
    assert hit_rate(ambient, 0, range(16)) < hit_rate(melodic, 0, range(16))
