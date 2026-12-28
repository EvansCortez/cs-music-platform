import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)

FOUR_ON_THE_FLOOR = [1, 0, 0, 0] * 4


def valid_grid():
    return [FOUR_ON_THE_FLOOR[:] for _ in range(4)]


def assert_valid_grid(grid):
    assert len(grid) == 4
    assert all(len(row) == 16 and set(row) <= {0, 1} for row in grid)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_frontend_contract_with_grid():
    response = client.post(
        "/generate-pattern", json={"style": "beat", "bpm": 128, "grid": valid_grid()}
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"style", "bpm", "grid", "model"}
    assert body["style"] == "beat"
    assert body["bpm"] == 128
    assert body["model"] == "markov-chain-v1"
    assert_valid_grid(body["grid"])


def test_request_without_grid_uses_defaults_and_style_seed():
    response = client.post("/generate-pattern", json={})
    assert response.status_code == 200
    body = response.json()
    assert body["style"] == "balanced"
    assert body["bpm"] == 120
    assert body["model"] == "markov-chain-v1/style-seed"
    assert_valid_grid(body["grid"])


def test_all_zero_grid_uses_style_seed():
    payload = {"style": "ambient", "bpm": 90, "grid": [[0] * 16 for _ in range(4)]}
    response = client.post("/generate-pattern", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "markov-chain-v1/style-seed"
    assert all(any(row) for row in body["grid"])


def test_seed_makes_response_reproducible():
    payload = {"style": "melodic", "bpm": 100, "grid": valid_grid(), "seed": 7}
    first = client.post("/generate-pattern", json=payload).json()
    second = client.post("/generate-pattern", json=payload).json()
    assert first == second


def _grid_with(track, step, value):
    grid = valid_grid()
    grid[track][step] = value
    return grid


@pytest.mark.parametrize(
    "grid",
    [
        [FOUR_ON_THE_FLOOR[:] for _ in range(3)],
        [FOUR_ON_THE_FLOOR[:] for _ in range(5)],
        [FOUR_ON_THE_FLOOR[:15] for _ in range(4)],
        [FOUR_ON_THE_FLOOR + [0] for _ in range(4)],
        _grid_with(0, 0, 2),
        _grid_with(1, 3, -1),
        _grid_with(2, 4, True),
        _grid_with(3, 8, "1"),
        _grid_with(3, 9, 0.5),
        "not a grid",
    ],
)
def test_invalid_grid_is_rejected(grid):
    response = client.post("/generate-pattern", json={"style": "balanced", "bpm": 120, "grid": grid})
    assert response.status_code == 422


@pytest.mark.parametrize("payload", [{"style": "polka"}, {"bpm": 20}, {"bpm": 300}])
def test_invalid_style_or_bpm_is_rejected(payload):
    response = client.post("/generate-pattern", json=payload)
    assert response.status_code == 422
