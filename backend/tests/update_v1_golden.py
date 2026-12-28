"""Golden-output cases for POST /generate-pattern (v1), and the script that records them.

The recorded responses live in tests/fixtures/v1_generate_pattern.json and are
checked by tests/test_v1_golden.py. Only re-record when a change to v1 output is
intended, and announce that change to the frontend:

    python tests/update_v1_golden.py
"""

import json
import re
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
FIXTURE_PATH = TESTS_DIR / "fixtures" / "v1_generate_pattern.json"

STYLES = ["balanced", "melodic", "beat", "ambient"]
SEEDS = [0, 7, 123456789]
BPMS = [120, 40, 240]  # paired with SEEDS so bpm passthrough is covered too


def _grid_with_hits(hits):
    grid = [[0] * 16 for _ in range(4)]
    for track, step in hits:
        grid[track][step] = 1
    return grid


# None means the "grid" key is sent as null; "omit" leaves the key out entirely.
GRIDS = {
    "omitted": "omit",
    "null": None,
    "empty": [[0] * 16 for _ in range(4)],
    "sparse": _grid_with_hits([(0, 5), (2, 8)]),
    "four_on_the_floor": [[1, 0, 0, 0] * 4 for _ in range(4)],
    # The example grid from docs/ARCHITECTURE.md.
    "mixed": [
        [1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 1, 0, 1, 0],
        [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0],
        [1, 0, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 1, 0],
        [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0],
    ],
    "full": [[1] * 16 for _ in range(4)],
}


def build_cases():
    cases = []
    for style in STYLES:
        for grid_name, grid in GRIDS.items():
            for seed, bpm in zip(SEEDS, BPMS):
                request = {"style": style, "bpm": bpm, "seed": seed}
                if grid != "omit":
                    request["grid"] = grid
                cases.append({"name": f"{style}/{grid_name}/seed{seed}", "request": request})
    return cases


CASES = build_cases()


def record():
    sys.path.insert(0, str(TESTS_DIR.parent))
    from fastapi.testclient import TestClient

    from main import app

    client = TestClient(app)
    recorded = []
    for case in CASES:
        response = client.post("/generate-pattern", json=case["request"])
        if response.status_code != 200:
            raise SystemExit(f"{case['name']}: expected 200, got {response.status_code}")
        recorded.append({**case, "response": response.json()})

    previous = {}
    if FIXTURE_PATH.exists():
        previous = {c["name"]: c["response"] for c in json.loads(FIXTURE_PATH.read_text())["cases"]}
    changed = [c["name"] for c in recorded if previous.get(c["name"]) != c["response"]]

    text = json.dumps({"endpoint": "POST /generate-pattern", "cases": recorded}, indent=1)
    # Keep each 16-step row on one line so diffs show which steps changed.
    text = re.sub(r"\[\s+([01](?:,\s+[01])*)\s+\]", lambda m: "[" + re.sub(r"\s+", "", m.group(1)) + "]", text)

    FIXTURE_PATH.parent.mkdir(exist_ok=True)
    FIXTURE_PATH.write_text(text + "\n")
    print(f"Recorded {len(recorded)} cases to {FIXTURE_PATH.relative_to(TESTS_DIR.parent)}")
    print(f"{len(changed)} new or changed" + (": " + ", ".join(changed) if changed and previous else ""))


if __name__ == "__main__":
    record()
