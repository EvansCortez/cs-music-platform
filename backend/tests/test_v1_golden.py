"""v1 /generate-pattern must keep producing exactly the recorded responses.

If one of these fails and the change to v1 output was intended, re-record with
`python tests/update_v1_golden.py` and announce the change to the frontend.
"""

import json

import pytest
from fastapi.testclient import TestClient

from main import app
from update_v1_golden import CASES, FIXTURE_PATH

client = TestClient(app)

RECORDED = json.loads(FIXTURE_PATH.read_text())["cases"]
RECORDED_BY_NAME = {case["name"]: case for case in RECORDED}


def test_fixture_covers_every_case():
    assert [case["name"] for case in RECORDED] == [case["name"] for case in CASES]
    for case in CASES:
        assert RECORDED_BY_NAME[case["name"]]["request"] == case["request"]


def test_fixture_covers_both_model_paths():
    models = {case["response"]["model"] for case in RECORDED}
    assert models == {"markov-chain-v1", "markov-chain-v1/style-seed"}


@pytest.mark.parametrize("name", [case["name"] for case in CASES])
def test_response_matches_recording(name):
    recorded = RECORDED_BY_NAME[name]
    response = client.post("/generate-pattern", json=recorded["request"])

    assert response.status_code == 200
    # Parsed JSON content must match; field order is not part of the contract (D13).
    assert response.json() == recorded["response"]
