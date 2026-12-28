"""Step 4: v2 output is identical across separate Python processes (contract section 10.1).

Each worker process (tests/determinism_worker.py) runs with a different
PYTHONHASHSEED, so string hashing, and therefore set and dict-of-str ordering,
differs between them. The same request corpus must produce identical parsed
JSON in every process, and in this test process too.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from random import Random

import pytest
from fastapi.testclient import TestClient

from main import app

TESTS_DIR = Path(__file__).resolve().parent
WORKER = TESTS_DIR / "determinism_worker.py"
HASH_SEEDS = ["0", "1", "4242"]

ROLES = ["drums", "bass", "chords", "lead", "pad", "other"]
PRESERVE = ["none", "pitches", "rhythm", "both"]
TONICS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
ID_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789-_éß"


def _random_id(rng, prefix):
    # Varied string ids, so any dependence on string-hash order would show up.
    return prefix + "".join(rng.choice(ID_ALPHABET) for _ in range(rng.randint(1, 10)))


def build_corpus(count=150):
    """Deterministic, varied, valid requests. Uses its own seeded Random, independent of hashing."""
    rng = Random(20261021)
    corpus = []
    for index in range(count):
        q = rng.choice([60, 120, 240, 480])
        length = rng.choice([1920, 3840, 7680, rng.randint(480, 8000)])
        notes, used_ids = [], set()
        for _ in range(rng.randint(1, 40)):
            pitch = rng.randint(36, 84)
            start = rng.randrange(0, length, q) if rng.random() < 0.7 else rng.randrange(0, length)
            duration = min(length - start, rng.choice([q, 2 * q, 3 * q, rng.randint(1, 600)]))
            overlaps = any(n["pitch"] == pitch and start < n["startTick"] + n["durationTicks"]
                           and n["startTick"] < start + duration for n in notes)
            note_id = _random_id(rng, "n")
            if overlaps or note_id in used_ids:
                continue
            used_ids.add(note_id)
            notes.append({"id": note_id, "pitch": pitch, "startTick": start,
                          "durationTicks": duration, "velocity": rng.randint(1, 127)})
        rng.shuffle(notes)
        locked = [n["id"] for n in notes if rng.random() < 0.2]
        clip_id = _random_id(rng, "clip-")
        corpus.append({
            "mode": "variation",
            "style": rng.choice(["balanced", "melodic", "beat", "ambient"]),
            "seed": rng.randint(0, 2**32 - 1),
            "key": {"tonic": rng.choice(TONICS), "scale": rng.choice(["major", "minor"])} if rng.random() < 0.7 else None,
            "tracks": [{"id": "track", "role": ROLES[index % len(ROLES)]}],
            "clips": [{"id": clip_id, "trackId": "track", "startTick": rng.randint(0, 10**6),
                       "lengthTicks": length, "notes": notes}],
            "targetClipIds": [clip_id],
            "options": {
                "amount": rng.choice([0.0, 0.25, 0.5, 0.75, 1.0, round(rng.random(), 3)]),
                "preserve": PRESERVE[(index // len(ROLES)) % len(PRESERVE)],
                "locks": [{"clipId": clip_id, "noteId": note_id} for note_id in locked],
                "quantizeTicks": q,
            },
        })
    return corpus


def run_worker(requests, hash_seed):
    env = {**os.environ, "PYTHONHASHSEED": hash_seed}
    completed = subprocess.run(
        [sys.executable, str(WORKER)],
        input=json.dumps({"requests": requests}),
        capture_output=True,
        text=True,
        env=env,
        cwd=str(TESTS_DIR.parent),
        timeout=300,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


@pytest.fixture(scope="module")
def corpus():
    return build_corpus()


@pytest.fixture(scope="module")
def worker_results(corpus):
    return {seed: run_worker(corpus, seed) for seed in HASH_SEEDS}


def test_workers_really_hash_strings_differently(worker_results):
    probes = {result["hashProbe"] for result in worker_results.values()}
    assert len(probes) == len(HASH_SEEDS)


def test_corpus_exercises_every_kind_of_edit(worker_results, corpus):
    responses = worker_results[HASH_SEEDS[0]]["responses"]
    assert all(r["status"] == 200 for r in responses)
    notes = [n for r in responses for n in r["body"]["candidates"][0]["clip"]["notes"]]
    origins = {n["origin"] for n in notes}
    changed = {field for n in notes for field in n.get("changed", [])}
    removed = sum(len(r["body"]["candidates"][0]["removedNotes"]) for r in responses)
    assert origins == {"source", "modified", "generated"}
    assert changed == {"pitch", "startTick", "durationTicks", "velocity"}
    assert removed > 0
    assert {r["tracks"][0]["role"] for r in corpus} == set(ROLES)


def test_responses_identical_across_processes(worker_results):
    first, *others = HASH_SEEDS
    expected = worker_results[first]["responses"]
    for seed in others:
        actual = worker_results[seed]["responses"]
        mismatches = [i for i, (a, b) in enumerate(zip(expected, actual)) if a != b]
        assert len(actual) == len(expected)
        assert mismatches == [], f"PYTHONHASHSEED={seed} differs from {first} on requests {mismatches[:10]}"


def test_responses_match_this_process(worker_results, corpus):
    client = TestClient(app)
    local = [{"status": r.status_code, "body": r.json()} for r in (client.post("/v2/generate", json=q) for q in corpus)]
    assert local == worker_results[HASH_SEEDS[0]]["responses"]


def test_capabilities_identical_across_processes(worker_results):
    assert len({json.dumps(r["capabilities"], sort_keys=True) for r in worker_results.values()}) == 1


def test_server_chosen_seed_replays_in_another_process(corpus):
    unseeded = [{k: v for k, v in request.items() if k != "seed"} for request in corpus[:30]]
    first = run_worker(unseeded, "7")["responses"]
    replay_requests = [{**request, "seed": response["body"]["seed"]} for request, response in zip(unseeded, first)]
    replay = run_worker(replay_requests, "8")["responses"]
    assert replay == first
