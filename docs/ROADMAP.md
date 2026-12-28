# Product Roadmap

## Phase 1: Browser DAW Prototype

* [x] DAW-style arrangement view
* [x] Web Audio playback engine
* [x] Track mute and volume controls
* [x] AI Composer pattern generation
* [x] Browser project save/load
* [x] MIDI export

## Phase 2: AI Composition Engine

* [x] Markov-chain continuation from the current grid
* [x] Style-aware pattern generation
* [x] MIDI dataset ingestion & holdout evaluation fixtures
* [x] Evaluation scripts for generated rhythm and melody density
* [x] API versioning for generation models (`/v2/capabilities`, `/v2/generate`)

## Phase 3: Producer Workflow

* [x] Pattern library with genre presets
* [x] Import and export project files as JSON
* [x] Export individual MIDI stems per track
* [x] Web MIDI output for external instruments and DAWs
* [x] Keyboard shortcuts for transport and editing

## Phase 4: Recording Tools

* [x] Microphone recording
* [x] Waveform regions
* [x] Basic clip trimming
* [x] Audio stem export (offline WAV mix & per-track stems)
* [x] Session tempo and key metadata (UI badge, MIDI key signature, WAV RIFF INFO)

## Phase 5: Native/Professional Integration

* [x] JUCE/VST prototype (`native/juce-plugin/`)
* [x] DAW sync experiments (`AudioPlayHead` + `/v2/bridge` transport sync)
* [x] Plugin-driven synth voice (filter cutoff/resonance + ADSR synced to Web Audio & JUCE)
* [x] Real-time MIDI bridge (`WS /v2/bridge`)
