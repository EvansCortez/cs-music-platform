"""Documentation must match real behaviour.

The runnable example in backend/README.md, the files in backend/examples/, and
the JSON examples in docs/AI_GENERATION_CONTRACT_V2.md (sections 4, 5 and 5.1)
are checked against live responses. If the model changes on purpose, regenerate
examples/variation_response.json and update the contract example in the same change.
"""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from main import app

BACKEND = Path(__file__).resolve().parent.parent
EXAMPLES = BACKEND / "examples"
README = (BACKEND / "README.md").read_text()
CONTRACT = (BACKEND.parent / "docs" / "AI_GENERATION_CONTRACT_V2.md").read_text()

client = TestClient(app)


def contract_json_after(heading):
    start = CONTRACT.index(heading)
    begin = CONTRACT.index("```json", start) + len("```json")
    return json.loads(CONTRACT[begin:CONTRACT.index("```", begin)])


def example(name):
    return json.loads((EXAMPLES / name).read_text())


def test_example_request_produces_documented_response():
    response = client.post("/v2/generate", json=example("variation_request.json"))
    assert response.status_code == 200
    assert response.json() == example("variation_response.json")


def test_contract_request_and_response_examples_match_the_files():
    assert contract_json_after("## 4. Request") == example("variation_request.json")
    assert contract_json_after("## 5. Response") == example("variation_response.json")


def test_contract_capabilities_example_matches_live_endpoint():
    assert contract_json_after("### 5.1 `GET /v2/capabilities`") == client.get("/v2/capabilities").json()


def test_readme_commands_use_the_example_files():
    assert "-d @examples/variation_request.json" in README
    assert "http://127.0.0.1:8001/v2/generate" in README
    assert "http://127.0.0.1:8001/v2/capabilities" in README
    assert "examples/variation_response.json" in README
