# CS Music Platform

A browser-based music production platform exploring digital signal processing (DSP), statistical music generation, real-time audio scheduling, MIDI & Web MIDI workflows, waveform recording, and native C++/JUCE plugin integration.

The platform is built as a decoupled 3-tier music technology system: a zero-dependency Web Audio DAW frontend, a Python/FastAPI generative AI & WebSocket bridge service, and a C++/JUCE VST3/AU synthesizer prototype.

## Architecture Overview

* **Tier 1 (Frontend — Session Studio):** A DAW-style web workstation built with the **Web Audio API**, **Web MIDI API**, **MediaRecorder**, and **OfflineAudioContext**, featuring an 8-bar arrangement timeline and a tabbed DAW inspector dock (Piano Roll, Audio & Waveforms, AI Variations, Native Bridge & Synth).
* **Tier 2 (Generative Engine & Real-Time Bridge):** A **Python/FastAPI** service providing Markov-chain rhythm and clip variation generation (`/v2/generate`, `/v2/capabilities`) plus a low-latency WebSocket MIDI/DAW sync hub (`/v2/bridge`). See [backend/INTEGRATION_HANDOFF.md](backend/INTEGRATION_HANDOFF.md).
* **Tier 3 (Native Hardware & Plugin Prototype):** A CMake **C++/JUCE 8** VST3/AU/Standalone 8-voice synthesizer prototype ([native/juce-plugin/](native/juce-plugin/README.md)) with host DAW `AudioPlayHead` sync and plugin-driven voice parameters.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the 3-tier system diagram and API contracts.

---

## Features

### Tier 1 — Browser DAW & Producer Workflow
* **Lookahead Scheduler & Metronome:** High-precision Web Audio clock (`AudioContext.currentTime`) lookahead scheduling with 1-bar, 2-bar, and 8-bar cycling, an accented beat metronome (`Click`), master volume slider, and real-time output peak meter.
* **Arrangement & Piano Roll:** Eight bars, up to 15 dynamic tracks (`+ Add Track` / remove track), miniature note previews inside Arrangement clips, in-key scale highlighting, audition-on-draw, multi-note selection, group dragging, edge resizing, and 100-action atomic undo/redo.
* **Pattern Library:** Built-in undoable genre presets (*Lo-Fi Chill*, *House Groove*, *Synthwave Drive*, *Neo-Soul Pocket*).
* **Synthesis, Studio Instruments, DSP Drums & Mastering Chain:** Per-track classic waveforms + built-in **Acoustic Piano**, **Rhodes EP**, **808 Sub Bass**, **Plucked Guitar**, and **Custom One-Shot Chromatic Sampler** (`Load One-Shot Sample`); synthesized Web Audio **DSP Drum Kit** (Kick, Snare, Clap, Closed/Open Hi-Hat); per-track **3-Band EQ** (`Low`, `Mid`, `High`); **Master Bus Limiter** (`DynamicsCompressorNode`); Master **Reverb** & **Delay** sends; and a live `<canvas>` **Oscilloscope / FFT Spectrum Visualizer**.
* **QWERTY Musical Keyboard & Marquee Selection:** Toggle `Keys` (`A–K` = `C4–C5`) to play live and Shift/playback-record into the active clip, plus click-and-drag rectangle marquee selection in the Piano Roll.
* **PWA & Offline Studio:** Installable web app manifest ([manifest.json](manifest.json)), offline app-shell Service Worker ([sw.js](sw.js)), and IndexedDB persistence for recorded mic takes, imported audio, and AI-rendered audio stems.
* **Keyboard Shortcuts:** `Space` (Play/Stop), `⌘/Ctrl+Z` (Undo), `⇧⌘/Ctrl+Z` / `⌘/Ctrl+Y` (Redo), `⌘/Ctrl+A` (Select All), `⌘/Ctrl+D` (Duplicate), `↑↓` (Transpose ±1 / `Shift` ±12), `←→` (Nudge ±1/16th), `Delete`/`Backspace` (Delete), `Escape` (Clear selection).
* **Project State & Metadata:** Version-2 JSON save/load/import/export, legacy v1 migration, and live session tempo/key/duration metadata.

### Recording, Audio & MIDI Export
* **Microphone Recording & Audio Import:** Capture mic takes via `MediaRecorder` or import audio files into timeline-synced **Waveform Regions** with 96-bar SVG waveform visualization.
* **Basic Clip Trimming:** Non-destructive start/end trimming with live visual dimming of trimmed-out regions (undoable).
* **MIDI & Stem Export:** Format-1 MIDI export (480 PPQ, conductor track with tempo + key signature meta-events, volume/pan CCs) for the full session or individual per-track `.mid` stems.
* **Offline WAV Export:** Pure-JS 16-bit PCM RIFF/WAVE encoder with `OfflineAudioContext` rendering for full mix (`session-mix.wav`) and per-track/region WAV stems, embedding session tempo and key in RIFF `LIST/INFO` metadata.
* **Web MIDI Output:** Direct hardware/virtual MIDI port output (`navigator.requestMIDIAccess()`) with timestamped Note On/Off, CC 7/10, and All Notes Off on stop.

### Tier 2 & 3 — AI Variations & Native Integration
* **Suno-Style AI Song Composer (`POST /v2/compose`):** Describe a song in plain English (mood, genre, BPM, key) to generate a complete 4-track arrangement (Lead, Harmony, Bass, Drums) with matched Reverb/Delay/Filter settings—fully editable and undoable.
* **AI Clip Variations & Live MIDI Import (`POST /v2/ingest-midi`):** Capability discovery (`/v2/capabilities`), single-clip Markov variation generation (`markov-notes 1.4.0`), reproducible seed input, A/B/C 3-take comparison, color-coded diff preview, clip-scoped note locks, atomic undoable acceptance, and direct `.mid` file import right into the studio (plus CLI `backend/ingest_midi.py`).
* **[untitled]-Style Release Studio & Music Platforms Hub:** Upload or auto-generate cover art, render a mastered stereo WAV into an inline listening player, export distributor-ready WAV + `release-manifest.json` packages (Apple Music, Spotify, SoundCloud, YouTube Music via DistroKid/TuneCore), inspect live platform connectors (`GET /v2/platforms`), and search real **Apple Music / iTunes** reference tracks (`GET /v2/platforms/search`) with 30-second audio previews and one-click `Match Vibe`.
* **Real-Time Native Bridge (`/v2/bridge`):** WebSocket hub relaying `midi`, `sync` (BPM/PPQ/transport), and `voice` parameter frames between Session Studio and external plugins/DAWs.
* **JUCE VST3/AU Prototype:** Polyphonic C++ synth voice + host DAW sync in [native/juce-plugin/](native/juce-plugin/README.md).

---

## Getting Started Locally

### Quick Start (Makefile)

```bash
# Run frontend (:8000) and FastAPI backend (:8001) together
make dev

# Run all frontend + backend test suites
make test
```

### Manual Setup

1. **Start the AI & WebSocket Bridge backend (`:8001`):**
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements-dev.txt
   uvicorn main:app --reload --port 8001
   ```

2. **Serve the frontend (`:8000`):**
   ```bash
   python3 -m http.server 8000
   ```

3. Open `http://localhost:8000` in your browser.

### Building the Native JUCE Plugin (Optional)

See [native/juce-plugin/README.md](native/juce-plugin/README.md) for CMake VST3/AU/Standalone build instructions.

---

## Running Tests

```bash
# Frontend unit & studio runtime tests (41+ tests)
node --test tests/*.test.cjs

# Backend API, Markov, quality, and WebSocket bridge tests (314+ tests)
cd backend && .venv/bin/pytest
```

See [docs/ROADMAP.md](docs/ROADMAP.md) for the completed 5-phase product roadmap.
