"""INTEGRATION_HANDOFF.md must match the running code.

Every JSON block tagged `<!-- handoff:NAME -->` is replayed against the live endpoints.
If the model or API changes on purpose, regenerate the handoff in the same change.
"""

import copy
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import v2_generate
from main import app

BACKEND = Path(__file__).resolve().parent.parent
HANDOFF = (BACKEND / "INTEGRATION_HANDOFF.md").read_text()
BLOCKS = {
    tag: json.loads(body)
    for tag, body in re.findall(r"<!-- handoff:([^>]+?) -->\n```json\n(.*?)\n```", HANDOFF, flags=re.S)
}

client = TestClient(app)


def candidate_id(request):
    return client.post("/v2/generate", json=request).json()["candidates"][0]["candidateId"]


def test_model_is_frozen_at_1_4_0():
    assert v2_generate.MODEL.version == "1.4.0"
    assert "markov-notes 1.4.0" in HANDOFF


def test_capabilities_block_matches():
    assert BLOCKS["capabilities response"] == client.get("/v2/capabilities").json()


def test_generate_example_matches_files_and_server():
    request = BLOCKS["generate request"]
    assert request == json.loads((BACKEND / "examples" / "variation_request.json").read_text())
    assert BLOCKS["generate response"] == json.loads((BACKEND / "examples" / "variation_response.json").read_text())
    assert client.post("/v2/generate", json=request).json() == BLOCKS["generate response"]


def test_provenance_example_matches_and_shows_every_kind_of_record():
    response = client.post("/v2/generate", json=BLOCKS["provenance request"]).json()
    assert response == BLOCKS["provenance response"]
    candidate = response["candidates"][0]
    assert {n["origin"] for n in candidate["clip"]["notes"]} == {"source", "modified", "generated"}
    assert candidate["removedNotes"]


def test_identity_table_matches():
    request = BLOCKS["generate request"]
    reversed_notes = copy.deepcopy(request)
    reversed_notes["clips"][0]["notes"].reverse()
    changed = copy.deepcopy(request)
    changed["clips"][0]["notes"][1]["velocity"] = 89
    assert BLOCKS["identity"] == {
        "sameRequest": candidate_id(request),
        "notesReversed": candidate_id(reversed_notes),
        "n2VelocityChangedTo89": candidate_id(changed),
        "seed43": candidate_id({**request, "seed": 43}),
    }
    assert BLOCKS["identity"]["sameRequest"] == BLOCKS["identity"]["notesReversed"]


@pytest.mark.parametrize("name", ["error-past-end", "error-unknown-field", "error-mode"])
def test_error_examples_match(name):
    tag = next(t for t in BLOCKS if t.startswith(f"{name} response"))
    status = int(tag.rsplit(" ", 1)[1])
    response = client.post("/v2/generate", json=BLOCKS[f"{name} request"])
    assert response.status_code == status
    assert response.json() == BLOCKS[tag]


def test_oversized_body_message_matches():
    request = copy.deepcopy(BLOCKS["generate request"])
    request["tracks"][0]["name"] = "x" * 1_048_576
    response = client.post("/v2/generate", json=request)
    assert response.status_code == 413
    assert json.dumps(response.json()) in HANDOFF
