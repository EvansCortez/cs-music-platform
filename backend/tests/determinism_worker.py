"""Worker for tests/test_v2_determinism.py, run in a separate Python process.

Reads {"requests": [...]} as JSON on stdin, sends each to POST /v2/generate
in-process, and writes the parsed responses, GET /v2/capabilities, and this
process's string-hash probe as JSON on stdout.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402


def main():
    payload = json.load(sys.stdin)
    client = TestClient(app)
    responses = []
    for request in payload["requests"]:
        response = client.post("/v2/generate", json=request)
        responses.append({"status": response.status_code, "body": response.json()})
    json.dump(
        {
            "hashProbe": hash("probe"),
            "capabilities": client.get("/v2/capabilities").json(),
            "responses": responses,
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
