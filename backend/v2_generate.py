"""POST /v2/generate and GET /v2/capabilities services.

Seed resolution, candidate ids (contract section 6.1) and response building for
single-clip variation. The variation itself is done by variation.py.
"""

import hashlib
import json
import secrets
from typing import Any, Dict, Optional, get_args

import variation
from v2_schema import (
    MAX_CLIP_TICKS,
    MAX_NOTES_PER_CLIP,
    MAX_SEED,
    PPQ,
    QUANTIZE_VALUES,
    Candidate,
    CandidateClip,
    CandidateNote,
    GenerateRequest,
    GenerateResponse,
    ModelInfo,
    RemovedNote,
    Role,
    VariationOptions,
)

API_VERSION = "2.0"
MAX_BODY_BYTES = 1_048_576  # 1 MiB, contract section 8

MODEL = ModelInfo(
    id="markov-notes",
    version="1.4.0",
    family="markov-chain",
    neural=False,
    trained_on="the target clip's notes plus built-in style priors",
)


def resolve_seed(seed: Optional[int]) -> int:
    return secrets.randbelow(MAX_SEED + 1) if seed is None else seed


def canonical_request(request: GenerateRequest, seed: int) -> str:
    """Contract section 6.1: defaults filled in, seed resolved, notes and locks sorted, compact sorted-key JSON."""
    data: Dict[str, Any] = request.model_dump(mode="json", by_alias=True)
    data["seed"] = seed
    for clip in data["clips"]:
        clip["notes"].sort(key=lambda n: (n["startTick"], n["pitch"], n["id"]))
    data["options"]["locks"].sort(key=lambda lock: (lock["clipId"], lock["noteId"]))
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def candidate_id(request: GenerateRequest, seed: int, model: ModelInfo) -> str:
    payload = f"{canonical_request(request, seed)}|{model.id}|{model.version}"
    return "cand-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def generate(request: GenerateRequest) -> GenerateResponse:
    seed = resolve_seed(request.seed)
    clip = request.clips[0]
    result = variation.vary(request, seed)

    candidate = Candidate(
        candidate_id=candidate_id(request, seed, MODEL),
        source_clip_id=clip.id,
        clip=CandidateClip(
            track_id=clip.track_id,
            start_tick=clip.start_tick,
            length_ticks=clip.length_ticks,
            notes=[CandidateNote(**note) for note in result.notes],
        ),
        removed_notes=[
            RemovedNote(clip_id=clip.id, note_id=note_id, reason="dropped") for note_id in result.removed_note_ids
        ],
        used_context_clip_ids=[],
    )

    return GenerateResponse(
        api_version=API_VERSION,
        mode=request.mode,
        seed=seed,
        style=request.style,
        bpm=request.bpm,
        model=MODEL,
        candidates=[candidate],
        warnings=result.warnings,
    )


def capabilities() -> Dict[str, Any]:
    """Contract section 5.1, built from the same constants the validation uses."""
    preserve = list(get_args(VariationOptions.model_fields["preserve"].annotation))
    return {
        "apiVersion": API_VERSION,
        "modes": {"variation": {"roles": list(get_args(Role)), "preserve": preserve}},
        "ppq": PPQ,
        "timeSignatures": [[4, 4]],
        "quantizeTicks": list(QUANTIZE_VALUES),
        "limits": {
            "tracks": 1,
            "clips": 1,
            "targetClips": 1,
            "notesPerClip": MAX_NOTES_PER_CLIP,
            "maxClipLengthTicks": MAX_CLIP_TICKS,
            "maxBodyBytes": MAX_BODY_BYTES,
        },
        "models": [{"id": MODEL.id, "version": MODEL.version, "family": MODEL.family, "neural": MODEL.neural}],
    }
