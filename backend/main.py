from random import Random
from typing import List, Literal, Optional

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

import bridge
import markov
import v2_generate
from v2_schema import GenerateRequest, GenerateResponse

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


@app.get("/v2/bridge/status")
def bridge_status():
    return bridge.hub.status()


@app.websocket("/v2/bridge")
async def bridge_ws(websocket: WebSocket):
    await bridge.hub.connect(websocket)
    try:
        while True:
            message = await websocket.receive_json()
            await bridge.hub.handle_message(websocket, message)
    except WebSocketDisconnect:
        await bridge.hub.disconnect(websocket)
    except Exception:
        await bridge.hub.disconnect(websocket)
