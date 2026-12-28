# CS Music Platform

A browser-based music production platform exploring digital signal processing (DSP), machine learning, real-time scheduling algorithms, MIDI workflows, and generative audio architectures. The project starts as a mini digital audio workstation (DAW) and scales toward AI-assisted composition tools for producers.

This is built as a portfolio-grade music technology project: the frontend behaves like a lightweight production environment, while the backend is shaped for ML-driven melody and rhythm generation.

## Architecture Overview

The system is designed in decoupled tiers to explore different paradigms of Computer Science:
*   **Tier 1 (Frontend):** A DAW-style client-side sequencer built with the HTML5 **Web Audio API**, including transport controls, timeline lanes, track controls, and a lookahead audio scheduling loop.
*   **Tier 2 (Generative Engine):** A **Python/FastAPI** service providing Markov-chain rhythm generation and note-based clip variations. See [the integration handoff](backend/INTEGRATION_HANDOFF.md).
*   **Tier 3 (Native Hardware - Future):** Low-latency **C++/JUCE** audio plugins capable of consuming MIDI data streams from the web frontend inside external Digital Audio Workstations (DAWs).

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the system diagram and API contract.

---

## Current Features (Tier 1 DAW Prototype)

*   **Lookahead Scheduler:** Uses a short JavaScript timer loop with the high-precision Web Audio hardware clock (`AudioContext.currentTime`) to schedule notes ahead of playback and reduce timing drift from UI rendering.
*   **Arrangement:** Eight bars, four instrument tracks, clip placement and length controls, independent duplication and deletion. Double-click an empty lane to create a clip.
*   **Piano Roll:** Click to draw notes or use Add Note. Shift-click to select several notes, or use Select All Notes. Drag selected notes together with their timing and pitch intervals preserved; duplicate or delete a selection in one undoable action. Right-edge resizing and numeric pitch, position, duration and velocity controls act on the focused note. Movement snaps to sixteenths and rejects collisions.
*   **Transport:** Audio-clock playback, one-bar or eight-bar cycling, duration-aware voices and an actual output peak meter. Tempo edits stop playback.
*   **Mixing:** Per-track mute, solo, volume and pan.
*   **AI Variations:** Discovers `/v2/capabilities`, requests a single-clip variation, auditions it temporarily, and accepts or rejects it. Selected notes can be protected from AI with clip-scoped locks. Acceptance rejects changes to protected notes and is undoable; stale input snapshots cannot be accepted. Locks are session-only generation settings and reset on project load, import or page reload. Manual edits remain available. Offline AI does not replace musical work with a fallback.
*   **Project State:** Version-2 clip/note documents, 100-action undo/redo, browser save/load, JSON import/download. Loading a v1 grid migrates it into one-bar clips inside an eight-bar project; the original storage key remains untouched.
*   **MIDI Export:** Format-1 file with conductor and named instrument tracks, 480 PPQ, independent note velocity, volume/pan controllers and an exact eight-bar end. All tracks are exported, including muted tracks.
*   **Synthesis:** Each track can select and audition four oscillator sounds (sine, triangle, saw and square). Choices are saved and undoable; no acoustic sample library, microphone recording or audio export yet.

---

## Tech Stack & API Paradigms

*   **Frontend Language:** JavaScript (ES6+)
*   **Audio Pipeline:** Web Audio API (AudioContext, Oscillators, Custom Gain Envelopes)
*   **AI/ML Backend:** Python / FastAPI, markov-notes 1.4.0 (statistical model; not a neural network)
*   **Layout & Styling:** Vanilla HTML5 / Responsive CSS Grid

---

## Getting Started Locally

Since the project uses standard web API components, you can run it instantly without heavy build steps:

1. Clone this repository to your machine:
   ```bash
   git clone https://github.com/EvansCortez/cs-music-platform.git
   ```
   
2. Navigate into the project folder:
   ```bash
   cd cs-music-platform
   ```
   
3. Serve the frontend over localhost so it can use the backend's allowed origin:
   ```bash
   python3 -m http.server 8000
   ```

4. Visit `http://localhost:8000`, select a clip, add notes in the piano roll, and press Play. Start the backend for AI variations.

Browser storage belongs to its original URL origin. If an old session was saved by opening `index.html` directly, open that same file URL, choose Load and Download Project, then import the downloaded JSON in the localhost studio. Migration never deletes the old save.

## Running the AI Backend

Editing, playback, save/load and export work without the backend. AI variation controls are enabled after capability discovery succeeds:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8001
```

Then run the frontend on port `8000`:

```bash
cd ..
python3 -m http.server 8000
```

## Next Milestones

Run frontend regression checks with `node --test tests/*.test.cjs`. `project.js` is the current document model and `studio.js` the UI/runtime; `app.js` is the previous grid prototype, retained but no longer loaded.

* Add sample-based instruments, rectangle selection and recording. Clip dragging currently moves one clip at a time on its existing track.
* Train a small ML model on MIDI/pattern data for style-aware melody and rhythm generation.
* Add recording-style audio tracks with waveform regions.
* Add live MIDI output support through the Web MIDI API.

See [docs/ROADMAP.md](docs/ROADMAP.md) for the full product roadmap.
