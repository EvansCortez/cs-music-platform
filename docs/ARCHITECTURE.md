# Architecture

CS Music Platform is structured as a browser-based DAW prototype with an AI generation service behind it.

```mermaid
flowchart LR
    UI["DAW UI\nTransport, timeline, mixer"] --> Matrix["Pattern Matrix\n4 tracks x 16 steps"]
    Matrix --> Audio["Web Audio Engine\nLookahead scheduler"]
    Matrix --> MIDI["MIDI Export\nStandard MIDI File"]
    UI --> Storage["Browser Storage\nProject save/load"]
    UI --> API["FastAPI AI Backend"]
    API --> Model["Generative Model Layer\nProbability baseline -> Markov -> trained MIDI model"]
```

## Frontend

The frontend is intentionally dependency-free while the product shape is still being explored. It owns:

* Transport controls and tempo state
* Track mute and volume controls
* The arrangement grid
* Web Audio synthesis and lookahead scheduling
* Browser-based project save/load
* Standard MIDI File export
* AI Composer API calls with local fallback

## Backend

The backend is a FastAPI service designed around a stable generation contract:

```http
POST /generate-pattern
Content-Type: application/json
```

```json
{
  "style": "balanced",
  "bpm": 120,
  "grid": [
    [1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 1, 0, 1, 0],
    [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0],
    [1, 0, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 1, 0],
    [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
  ]
}
```

The current backend model is a probability baseline. The contract is shaped so the implementation can evolve into Markov chains, learned transition models, or a MIDI-trained neural model without changing the frontend UI.

## Industry Direction

The project is aiming toward a music-production platform, not just a coding demo. The roadmap prioritizes workflows that working producers recognize:

* Pattern generation and continuation
* MIDI export and DAW handoff
* Session save/load
* Track lanes and mixer controls
* Future waveform recording
* Future live MIDI output
