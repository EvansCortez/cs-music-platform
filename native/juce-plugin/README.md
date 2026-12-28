# CS Music Synth — Tier 3 JUCE / VST3 / AU Prototype

A C++/JUCE 8 synthesizer plugin prototype for **CS Music Platform (Phase 5: Native/Professional Integration)**.

## Features
- **Plugin-Driven Synth Voice (`Source/SynthVoice.h`)**: 8-voice polyphonic synthesizer with Sine, Triangle, Sawtooth, and Square oscillators, ADSR envelope, and State Variable resonant low-pass filter matching the web Session Studio voice parameters.
- **DAW Sync (`Source/PluginProcessor.cpp`)**: Reads host DAW transport metadata (`AudioPlayHead::PositionInfo`: BPM, PPQ position, and play/stop state) in real time and displays it in the plugin UI.
- **Real-Time MIDI Bridge**: Accepts standard MIDI input from macOS IAC Driver / virtual MIDI ports driven by the Session Studio Web MIDI output or the FastAPI `/v2/bridge` WebSocket hub.

## Building (macOS / Linux / Windows)

Requires CMake 3.22+ and a C++17 compiler (Xcode CLT on macOS, MSVC on Windows, GCC/Clang on Linux):

```bash
cd native/juce-plugin
cmake -B build
cmake --build build --config Release
```

To use a local JUCE checkout instead of fetching from GitHub:

```bash
cmake -B build -DJUCE_DIR=/path/to/JUCE
cmake --build build --config Release
```

Built targets:
- `CS Music Synth.vst3`
- `CS Music Synth.component` (AU on macOS)
- `CS Music Synth.app` (Standalone)

## Connecting to Session Studio
1. Start the FastAPI backend (`uvicorn main:app --port 8001`) and frontend (`python3 -m http.server 8000`).
2. Route MIDI from Session Studio via **MIDI Out** (e.g. macOS IAC Driver) directly into your DAW track hosting `CS Music Synth`, or connect external bridge clients to `ws://127.0.0.1:8001/v2/bridge`.
