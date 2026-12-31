import base64
from random import Random
from typing import List, Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

import bridge
import composer
import ingest_midi
import markov
import neural_audio
import platforms
import v2_generate
from v2_schema import GenerateRequest, GenerateResponse, Key, MAX_SEED

V2_MAX_BODY_BYTES = v2_generate.MAX_BODY_BYTES


StyleName = Literal["balanced", "melodic", "beat", "ambient"]


class GeneratePatternRequest(BaseModel):
    style: StyleName = "balanced"
    bpm: int = Field(default=120, ge=40, le=240)
    grid: Optional[List[List[int]]] = None
    # Optional, for reproducible output. Not required by the frontend.
    seed: Optional[int] = None

    @field_validator("grid", mode="before")
    @classmethod
    def check_grid_shape(cls, grid):
        if grid is None:
            return grid
        return markov.validate_grid(grid)


class GeneratePatternResponse(BaseModel):
    style: StyleName
    bpm: int
    grid: List[List[int]]
    model: str


class ComposeRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=400)
    bars: int = Field(default=4, ge=1, le=8)
    seed: Optional[int] = Field(default=None, ge=0, le=MAX_SEED)
    bpm: Optional[int] = Field(default=None, ge=70, le=180)
    key: Optional[Key] = None


class ComposeAudioRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=400)
    bars: int = Field(default=4, ge=1, le=8)
    seed: Optional[int] = Field(default=None, ge=0, le=MAX_SEED)
    lyrics: Optional[str] = Field(default=None, max_length=800)


class IngestMidiRequest(BaseModel):
    filename: str = Field(default="imported.mid", max_length=128)
    dataBase64: str = Field(..., min_length=8)
    style: StyleName = "balanced"
    maxBars: int = Field(default=8, ge=1, le=8)


app = FastAPI(title="CS Music Platform AI Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def limit_v2_body_size(request: Request, call_next):
    # Rejects oversized v2 bodies before they are parsed. Only bodies that declare
    # a Content-Length are checked; v1 routes are unaffected.
    if request.url.path.startswith("/v2/"):
        length = request.headers.get("content-length")
        if length is not None and length.isdigit() and int(length) > V2_MAX_BODY_BYTES:
            return JSONResponse(
                status_code=413,
                content={"detail": f"request body exceeds {V2_MAX_BODY_BYTES} bytes"},
            )
    return await call_next(request)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/generate-pattern", response_model=GeneratePatternResponse)
def generate_pattern(payload: GeneratePatternRequest):
    grid, model_name = markov.generate(payload.style, payload.grid, Random(payload.seed))

    return GeneratePatternResponse(
        style=payload.style,
        bpm=payload.bpm,
        grid=grid,
        model=model_name,
    )


@app.post("/v2/generate", response_model=GenerateResponse, response_model_exclude_none=True)
def generate_v2(payload: GenerateRequest):
    return v2_generate.generate(payload)


@app.get("/v2/capabilities")
def capabilities_v2():
    return v2_generate.capabilities()


@app.post("/v2/compose")
def compose_v2(payload: ComposeRequest):
    key_dict = payload.key.model_dump() if payload.key else None
    return composer.compose(
        prompt=payload.prompt,
        bars=payload.bars,
        seed=payload.seed,
        bpm=payload.bpm,
        key=key_dict,
    )


@app.post("/v2/ingest-midi")
def ingest_midi_v2(payload: IngestMidiRequest):
    try:
        raw = base64.b64decode(payload.dataBase64, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 MIDI payload.")
    if len(raw) > V2_MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="MIDI file exceeds 1 MiB limit.")
    try:
        prefix = payload.filename.rsplit(".", 1)[0] or "midi"
        return ingest_midi.ingest_midi_bytes(
            raw,
            name_prefix=prefix,
            style=payload.style,
            max_bars=payload.maxBars,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.get("/v2/platforms")
def platforms_status():
    return platforms.platform_status()


@app.get("/v2/platforms/search")
def platforms_search(
    q: str = Query(..., min_length=1, max_length=120),
    source: Literal["apple-music", "deezer", "spotify", "melon", "qq-music", "line-music"] = Query(default="apple-music"),
    country: str = Query(default="US", min_length=2, max_length=2),
    limit: int = Query(default=6, ge=1, le=15),
):
    try:
        return platforms.search_catalog(q, source=source, limit=limit, country=country)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Catalog search failed: {exc}")


@app.get("/v2/neural/status")
def neural_status_v2():
    return neural_audio.neural_status()


@app.post("/v2/compose-audio")
def compose_audio_v2(payload: ComposeAudioRequest):
    return neural_audio.compose_audio_stem(
        prompt=payload.prompt,
        bars=payload.bars,
        seed=payload.seed,
        lyrics=payload.lyrics,
    )


@app.get("/v2/bridge/status")
def bridge_status(room: str = Query(default="default", max_length=32)):
    return bridge.hub.status(room=room)


@app.websocket("/v2/bridge")
async def bridge_ws(websocket: WebSocket, room: str = "default"):
    await bridge.hub.connect(websocket, room=room)
    try:
        while True:
            message = await websocket.receive_json()
            await bridge.hub.handle_message(websocket, message)
    except WebSocketDisconnect:
        await bridge.hub.disconnect(websocket)
    except Exception:
        await bridge.hub.disconnect(websocket)
