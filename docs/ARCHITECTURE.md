# Architecture

CS Music Platform is structured as a decoupled 3-tier music production system combining a zero-dependency browser DAW, a FastAPI generative AI & WebSocket bridge backend, and a native C++/JUCE VST3/AU plugin prototype.

```mermaid
flowchart LR
    subgraph Tier1["Tier 1: Browser Session Studio (:8000)"]
        UI["DAW UI\nTransport, Arrangement, Tabbed Dock"]
        Model["Project Model (project.js)\nClips, Notes, Presets, Audio Regions"]
        WebAudio["Web Audio Engine\nLookahead Scheduler + Biquad Filter + Offline WAV"]
        WebMIDI["Web MIDI Output\nHardware / IAC Driver"]
        Recorder["Mic Recorder & Importer\nSVG Waveform Regions + Trimming"]
    end

    subgraph Tier2["Tier 2: FastAPI Service (:8001)"]
        GenAPI["REST API\n/v2/capabilities, /v2/generate"]
        Markov["Markov Engine\nmarkov-notes 1.4.0"]
        BridgeWS["WebSocket Hub\n/v2/bridge (MIDI, DAW Sync, Voice)"]
    end

    subgraph Tier3["Tier 3: Native Plugin (C++/JUCE 8)"]
        JUCE["CS Music Synth (VST3 / AU)\n8-Voice DSP Synth + Host DAW Sync"]
    end

    UI --> Model
    Model --> WebAudio
    Model --> WebMIDI
    Recorder --> Model
    UI --> GenAPI
    GenAPI --> Markov
    UI <--> BridgeWS
    BridgeWS <--> JUCE
    WebMIDI --> JUCE
```

## Tier 1 — Frontend (`index.html`, `project.js`, `studio.js`, `studio.css`)

The frontend is intentionally dependency-free (vanilla ES6+, HTML5, CSS Grid/Flexbox) so audio timing and state management remain transparent and fast:

* **Document & Export Layer (`project.js`):** Version-2 project schema validation, 100-step atomic `History` undo/redo, built-in genre `patternLibrary`, Format-1 MIDI & per-track stem encoder (with tempo & key signature meta-events), pure-JS 16-bit PCM RIFF/WAVE encoder (`encodeWav` with `LIST/INFO` tempo/key metadata), waveform peak extraction (`computePeaks`), and audio region trimming (`trimRegion`).
* **DAW Runtime & UI (`studio.js`):** Lookahead Web Audio scheduler, per-track synth voice (4 waveforms + resonant low-pass filter + ADSR), `MediaRecorder` mic capture & audio import, `OfflineAudioContext` WAV mix/stem renderer, Web MIDI port output, keyboard shortcuts, and `/v2/bridge` WebSocket client.
* **Tabbed Inspector Dock:** Transport and the 8-bar Arrangement stay visible at the top while the bottom dock switches cleanly between **Piano Roll**, **Audio & Waveforms**, **AI Variations**, and **Native Bridge & Synth**.

## Tier 2 — FastAPI Backend (`backend/`)

* **Generative API (`main.py`, `v2_generate.py`, `v2_schema.py`, `variation.py`):** Implements the v2 single-clip variation contract ([docs/AI_GENERATION_CONTRACT_V2.md](AI_GENERATION_CONTRACT_V2.md)) with deterministic seeded Markov generation, clip-scoped note locks, and strict Pydantic validation. Legacy v1 (`POST /generate-pattern`, `markov.py`) is preserved for compatibility.
* **Real-Time Bridge (`bridge.py`):** WebSocket pub/sub hub at `WS /v2/bridge` (with `GET /v2/bridge/status`) relaying low-latency `midi`, `sync`, and `voice` frames between browser studio sessions and connected native plugins or DAW helpers.

## Tier 3 — Native C++/JUCE Plugin (`native/juce-plugin/`)

* **DSP Synth Voice (`Source/SynthVoice.h`):** 8-voice polyphonic synthesizer mirroring Session Studio's 4 oscillator shapes, ADSR envelope, and State Variable resonant low-pass filter.
* **Host DAW Sync (`Source/PluginProcessor.cpp`):** Reads `juce::AudioPlayHead::PositionInfo` (host BPM, PPQ position, play/stop state) on the audio thread and surfaces live sync status in `PluginEditor`.
