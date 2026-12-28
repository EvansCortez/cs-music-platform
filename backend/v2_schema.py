"""Request and response models for POST /v2/generate.

Implements the validation rules in docs/AI_GENERATION_CONTRACT_V2.md (sections 2-4
and 8). JSON fields are camelCase; unknown fields are rejected everywhere so a typo
can't be silently ignored.
"""

from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr, model_validator
from pydantic.alias_generators import to_camel

PPQ = 480
TICKS_PER_BAR = 4 * PPQ
MAX_CLIP_TICKS = 64 * TICKS_PER_BAR  # 122 880
MAX_NOTES_PER_CLIP = 2048
MAX_SONG_TICK = 2_147_483_647
MAX_SEED = 2**32 - 1
QUANTIZE_VALUES = (60, 120, 240, 480)
GENERATED_ID_PREFIX = "gen-"

Id = Annotated[StrictStr, Field(min_length=1, max_length=64)]
Style = Literal["balanced", "melodic", "beat", "ambient"]
Role = Literal["drums", "bass", "chords", "lead", "pad", "other"]
Tonic = Literal["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


class ContractModel(BaseModel):
    """Request side: camelCase JSON only, unknown fields rejected."""

    model_config = ConfigDict(alias_generator=to_camel, extra="forbid")


class ResponseModel(BaseModel):
    """Response side: built in Python by field name, serialized as camelCase."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Note(ContractModel):
    id: Id
    pitch: Annotated[StrictInt, Field(ge=0, le=127)]
    start_tick: Annotated[StrictInt, Field(ge=0)]
    duration_ticks: Annotated[StrictInt, Field(gt=0)]
    velocity: Annotated[StrictInt, Field(ge=1, le=127)]

    @model_validator(mode="after")
    def check_id_prefix(self):
        if self.id.startswith(GENERATED_ID_PREFIX):
            raise ValueError(f"note id {self.id!r} must not start with {GENERATED_ID_PREFIX!r}")
        return self

    @property
    def end_tick(self) -> int:
        return self.start_tick + self.duration_ticks


class Clip(ContractModel):
    id: Id
    track_id: Id
    start_tick: Annotated[StrictInt, Field(ge=0, le=MAX_SONG_TICK)]
    length_ticks: Annotated[StrictInt, Field(ge=1, le=MAX_CLIP_TICKS)]
    notes: Annotated[List[Note], Field(max_length=MAX_NOTES_PER_CLIP)]

    @model_validator(mode="after")
    def check_notes(self):
        seen = set()
        for note in self.notes:
            if note.id in seen:
                raise ValueError(f"clip {self.id!r}: duplicate note id {note.id!r}")
            seen.add(note.id)
            if note.end_tick > self.length_ticks:
                raise ValueError(
                    f"clip {self.id!r}: note {note.id!r} ends at tick {note.end_tick}, "
                    f"past the clip length {self.length_ticks}"
                )

        by_pitch = sorted(self.notes, key=lambda n: (n.pitch, n.start_tick))
        for earlier, later in zip(by_pitch, by_pitch[1:]):
            if earlier.pitch == later.pitch and later.start_tick < earlier.end_tick:
                raise ValueError(
                    f"clip {self.id!r}: notes {earlier.id!r} and {later.id!r} overlap on pitch {later.pitch}"
                )
        return self


class Track(ContractModel):
    id: Id
    name: Optional[Annotated[StrictStr, Field(max_length=64)]] = None
    role: Role


class Key(ContractModel):
    tonic: Tonic
    scale: Literal["major", "minor"]


class Lock(ContractModel):
    clip_id: Id
    note_id: Id


class VariationOptions(ContractModel):
    quantize_ticks: StrictInt = 120
    amount: Annotated[StrictFloat, Field(ge=0.0, le=1.0)] = 0.3
    preserve: Literal["none", "pitches", "rhythm", "both"] = "none"
    locks: List[Lock] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_quantize(self):
        if self.quantize_ticks not in QUANTIZE_VALUES:
            raise ValueError(f"quantizeTicks must be one of {list(QUANTIZE_VALUES)}")
        return self


class GenerateRequest(ContractModel):
    mode: Literal["variation"]
    style: Style = "balanced"
    bpm: Annotated[StrictInt, Field(ge=40, le=240)] = 120
    time_signature: List[StrictInt] = Field(default_factory=lambda: [4, 4])
    ppq: StrictInt = PPQ
    seed: Optional[Annotated[StrictInt, Field(ge=0, le=MAX_SEED)]] = None
    key: Optional[Key] = None
    tracks: Annotated[List[Track], Field(min_length=1, max_length=1)]
    clips: Annotated[List[Clip], Field(min_length=1, max_length=1)]
    target_clip_ids: Annotated[List[Id], Field(min_length=1, max_length=1)]
    options: VariationOptions = Field(default_factory=VariationOptions)

    @model_validator(mode="after")
    def check_cross_references(self):
        if self.time_signature != [4, 4]:
            raise ValueError("timeSignature must be [4, 4]")
        if self.ppq != PPQ:
            raise ValueError(f"ppq must be {PPQ}")

        clip, track = self.clips[0], self.tracks[0]
        if clip.track_id != track.id:
            raise ValueError(f"clip {clip.id!r} refers to track {clip.track_id!r}, which is not in tracks")
        if self.target_clip_ids != [clip.id]:
            raise ValueError("targetClipIds must contain exactly the id of the one clip in clips")

        note_ids = {note.id for note in clip.notes}
        seen = set()
        for lock in self.options.locks:
            pair = (lock.clip_id, lock.note_id)
            if pair in seen:
                raise ValueError(f"duplicate lock {lock.clip_id!r}/{lock.note_id!r}")
            seen.add(pair)
            if lock.clip_id not in self.target_clip_ids:
                raise ValueError(f"lock refers to clip {lock.clip_id!r}, which is not a target clip")
            if lock.note_id not in note_ids:
                raise ValueError(f"lock refers to note {lock.note_id!r}, which is not in clip {lock.clip_id!r}")
        return self


# --- response -----------------------------------------------------------------


class ModelInfo(ResponseModel):
    id: str
    version: str
    family: str
    neural: bool
    trained_on: str


class CandidateNote(ResponseModel):
    id: str
    pitch: int
    start_tick: int
    duration_ticks: int
    velocity: int
    origin: Literal["source", "modified", "generated"]
    changed: Optional[List[Literal["pitch", "startTick", "durationTicks", "velocity"]]] = None


class CandidateClip(ResponseModel):
    track_id: str
    start_tick: int
    length_ticks: int
    notes: List[CandidateNote]


class RemovedNote(ResponseModel):
    clip_id: str
    note_id: str
    reason: Literal["dropped"]


class Candidate(ResponseModel):
    candidate_id: str
    source_clip_id: str
    clip: CandidateClip
    removed_notes: List[RemovedNote]
    used_context_clip_ids: List[str]


class GenerateResponse(ResponseModel):
    api_version: Literal["2.0"]
    mode: Literal["variation"]
    seed: int
    style: Style
    bpm: int
    model: ModelInfo
    candidates: List[Candidate]
    warnings: List[str]
