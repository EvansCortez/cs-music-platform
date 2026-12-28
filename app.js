let audioCtx = null;
let masterGain = null;
let isPlaying = false;
let bpm = 120;

const stepsCount = 16;
const projectStorageKey = 'cs-music-platform-project-v1';
const aiBackendUrl = 'http://127.0.0.1:8001/generate-pattern';
const tracks = [
    { name: 'Lead', role: 'Pluck Synth', note: 'C5', midi: 72, frequency: 523.25, wave: 'sine', volume: 0.72, muted: false },
    { name: 'Harmony', role: 'Pad Layer', note: 'A4', midi: 69, frequency: 440.00, wave: 'triangle', volume: 0.58, muted: false },
    { name: 'Bass', role: 'Low Synth', note: 'G3', midi: 55, frequency: 196.00, wave: 'sawtooth', volume: 0.64, muted: false },
    { name: 'Pulse', role: 'Click Track', note: 'E4', midi: 64, frequency: 329.63, wave: 'square', volume: 0.38, muted: false }
];

const rowsCount = tracks.length;
const gridMatrix = Array(rowsCount).fill(null).map(() => Array(stepsCount).fill(0));

let currentStep = 0;
let nextNoteTime = 0.0;
let lookahead = 25.0;
let scheduleAheadTime = 0.1;
let timerId = null;
let animationId = null;
let transportGeneration = 0;
let starting = false;
let analyser = null;
let meterSamples = null;
const voices = new Set();
const visualEvents = [];

const startBtn = document.getElementById('start-btn');
const bpmSlider = document.getElementById('bpm-slider');
const bpmDisplay = document.getElementById('bpm-display');
const barDisplay = document.getElementById('bar-display');
const timeline = document.getElementById('timeline');
const gridContainer = document.getElementById('sequencer-grid');
const channelList = document.getElementById('channel-list');
const aiStyle = document.getElementById('ai-style');
const aiGenerateBtn = document.getElementById('ai-generate-btn');
const aiStatus = document.getElementById('ai-status');
const saveProjectBtn = document.getElementById('save-project-btn');
const loadProjectBtn = document.getElementById('load-project-btn');
const exportMidiBtn = document.getElementById('export-midi-btn');
const clearProjectBtn = document.getElementById('clear-project-btn');

buildTimeline();
buildArrangement();
buildChannelList();

function buildTimeline() {
    const spacer = document.createElement('div');
    spacer.className = 'timeline-spacer';
    spacer.textContent = 'Tracks';
    timeline.appendChild(spacer);

    for (let step = 0; step < stepsCount; step++) {
        const marker = document.createElement('div');
        marker.className = 'timeline-step';
        marker.textContent = step % 4 === 0 ? `${Math.floor(step / 4) + 1}` : '.';
        if (step % 4 === 0) marker.classList.add('downbeat');
        timeline.appendChild(marker);
    }
}

function buildArrangement() {
    tracks.forEach((track, rowIndex) => {
        const row = document.createElement('div');
        row.className = 'track-row';

        const strip = document.createElement('div');
        strip.className = 'track-strip';

        const trackText = document.createElement('div');
        const name = document.createElement('p');
        name.className = 'track-name';
        name.textContent = track.name;
        const role = document.createElement('span');
        role.className = 'track-role';
        role.textContent = `${track.role} · ${track.note}`;
        trackText.append(name, role);

        const controls = document.createElement('div');
        controls.className = 'track-controls';

        const muteBtn = document.createElement('button');
        muteBtn.className = 'mute-btn';
        muteBtn.type = 'button';
        muteBtn.textContent = 'M';
        muteBtn.setAttribute('aria-label', `Mute ${track.name}`);
        muteBtn.setAttribute('aria-pressed', 'false');
        muteBtn.addEventListener('click', () => {
            track.muted = !track.muted;
            muteBtn.classList.toggle('active', track.muted);
            muteBtn.setAttribute('aria-pressed', String(track.muted));
            renderChannelList();
        });

        const volume = document.createElement('input');
        volume.className = 'volume-slider';
        volume.type = 'range';
        volume.min = '0';
        volume.max = '100';
        volume.value = String(Math.round(track.volume * 100));
        volume.setAttribute('aria-label', `${track.name} volume`);
        volume.addEventListener('input', () => {
            track.volume = Number(volume.value) / 100;
            renderChannelList();
        });

        controls.append(muteBtn, volume);
        strip.append(trackText, controls);
        row.appendChild(strip);

        for (let step = 0; step < stepsCount; step++) {
            const btn = document.createElement('button');
            btn.className = 'note-btn';
            btn.type = 'button';
            btn.setAttribute('aria-pressed', 'false');
            btn.setAttribute('aria-label', `${track.name} ${track.note} step ${step + 1}`);
            btn.dataset.row = rowIndex;
            btn.dataset.step = step;
            btn.addEventListener('click', () => {
                const isActive = gridMatrix[rowIndex][step] === 0;
                setStep(rowIndex, step, isActive);
            });
            row.appendChild(btn);
        }

        gridContainer.appendChild(row);
    });
}

function buildChannelList() {
    renderChannelList();
}

function renderChannelList() {
    channelList.textContent = '';

    tracks.forEach((track) => {
        const channel = document.createElement('div');
        channel.className = 'channel';

        const name = document.createElement('strong');
        name.textContent = track.name;
        const value = document.createElement('span');
        value.textContent = track.muted ? 'Muted' : `${Math.round(track.volume * 100)}%`;

        channel.append(name, value);
        channelList.appendChild(channel);
    });
}

function setStep(rowIndex, step, isActive) {
    gridMatrix[rowIndex][step] = isActive ? 1 : 0;
    const btn = document.querySelector(`[data-row="${rowIndex}"][data-step="${step}"]`);
    if (!btn) return;

    btn.classList.toggle('active', isActive);
    btn.setAttribute('aria-pressed', String(isActive));
}

function clearPattern() {
    for (let rowIndex = 0; rowIndex < rowsCount; rowIndex++) {
        for (let step = 0; step < stepsCount; step++) {
            setStep(rowIndex, step, false);
        }
    }
}

function localPatternGrid(style) {
    const profiles = {
        balanced: [
            [0, 3, 5, 7, 10, 12, 14],
            [0, 4, 8, 12],
            [0, 6, 8, 14],
            [0, 4, 8, 12]
        ],
        melodic: [
            [0, 2, 4, 7, 9, 11, 14, 15],
            [0, 5, 8, 13],
            [0, 8],
            [0, 8, 12]
        ],
        beat: [
            [3, 7, 11, 15],
            [4, 12],
            [0, 3, 6, 8, 11, 14],
            [0, 2, 4, 6, 8, 10, 12, 14]
        ],
        ambient: [
            [1, 6, 10, 15],
            [0, 7, 12],
            [0, 12],
            [4, 12]
        ]
    };

    const nextGrid = Array(rowsCount).fill(null).map(() => Array(stepsCount).fill(0));
    const selectedProfile = profiles[style] || profiles.balanced;
    selectedProfile.forEach((steps, rowIndex) => {
        steps.forEach((step) => {
            nextGrid[rowIndex][step] = Math.random() > 0.2 ? 1 : 0;
        });
    });

    addProbableContinuation(nextGrid, style);
    return nextGrid;
}

function applyPatternGrid(nextGrid) {
    validateGrid(nextGrid);
    clearPattern();

    for (let rowIndex = 0; rowIndex < rowsCount; rowIndex++) {
        for (let step = 0; step < stepsCount; step++) {
            setStep(rowIndex, step, nextGrid[rowIndex]?.[step] === 1);
        }
    }
}

function generatePattern(style) {
    applyPatternGrid(localPatternGrid(style));
    aiStatus.textContent = `Generated a ${style} pattern with a local probability model. Backend ML can replace this generator later.`;
}

async function generatePatternWithAI() {
    if (aiGenerateBtn.disabled) return;
    aiGenerateBtn.disabled = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 3000);
    const style = aiStyle.value;
    aiStatus.textContent = 'Requesting pattern from AI backend...';

    try {
        const response = await fetch(aiBackendUrl, {
            signal: controller.signal,
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                style,
                bpm,
                grid: gridMatrix
            })
        });

        if (!response.ok) {
            throw new Error(`AI backend returned ${response.status}`);
        }

        const data = await response.json();
        applyPatternGrid(data.grid);
        aiStatus.textContent = `Generated a ${data.style} pattern with ${data.model}.`;
    } catch (error) {
        applyPatternGrid(localPatternGrid(style));
        aiStatus.textContent = `Generated a ${style} pattern locally. Start the Python backend for API-powered generation.`;
    } finally {
        clearTimeout(timeout);
        aiGenerateBtn.disabled = false;
    }
}

function addProbableContinuation(nextGrid, style) {
    const densityByStyle = {
        balanced: 0.16,
        melodic: 0.22,
        beat: 0.2,
        ambient: 0.08
    };
    const density = densityByStyle[style] || densityByStyle.balanced;

    for (let step = 1; step < stepsCount; step++) {
        const previousLead = nextGrid[0][step - 1] === 1;
        const onDownbeat = step % 4 === 0;

        if (previousLead && Math.random() < density) {
            nextGrid[0][step] = 1;
        }

        if (onDownbeat && Math.random() < density + 0.1) {
            nextGrid[2][step] = 1;
        }
    }
}

function getProjectState() {
    return {
        version: 1,
        bpm,
        style: aiStyle.value,
        tracks: tracks.map((track) => ({
            name: track.name,
            muted: track.muted,
            volume: track.volume
        })),
        grid: gridMatrix.map((row) => [...row])
    };
}

function validateGrid(grid) {
    if (!Array.isArray(grid) || grid.length !== rowsCount || grid.some((row) =>
        !Array.isArray(row) || row.length !== stepsCount || row.some((cell) => cell !== 0 && cell !== 1))) {
        throw new Error('Expected a binary 4x16 pattern.');
    }
}

function applyProjectState(project) {
    if (!project || project.version !== 1 || !Number.isFinite(project.bpm) ||
        project.bpm < 70 || project.bpm > 180 ||
        !['balanced', 'melodic', 'beat', 'ambient'].includes(project.style) ||
        !Array.isArray(project.tracks) || project.tracks.length !== rowsCount ||
        project.tracks.some((track) => !track || typeof track.muted !== 'boolean' ||
            !Number.isFinite(track.volume) || track.volume < 0 || track.volume > 1)) {
        throw new Error('Invalid session data.');
    }
    validateGrid(project.grid);

    bpm = project.bpm;
    bpmSlider.value = String(bpm);
    bpmDisplay.textContent = `${bpm} BPM`;

    if (project.style) {
        aiStyle.value = project.style;
    }

    tracks.forEach((track, rowIndex) => {
        const savedTrack = project.tracks?.[rowIndex];
        if (savedTrack) {
            track.muted = Boolean(savedTrack.muted);
            track.volume = savedTrack.volume;
        }

        const trackRow = document.querySelectorAll('.track-row')[rowIndex];
        const muteBtn = trackRow?.querySelector('.mute-btn');
        const volume = trackRow?.querySelector('.volume-slider');
        if (muteBtn) {
            muteBtn.classList.toggle('active', track.muted);
            muteBtn.setAttribute('aria-pressed', String(track.muted));
        }
        if (volume) {
            volume.value = String(Math.round(track.volume * 100));
        }
    });

    for (let rowIndex = 0; rowIndex < rowsCount; rowIndex++) {
        for (let step = 0; step < stepsCount; step++) {
            setStep(rowIndex, step, project.grid[rowIndex]?.[step] === 1);
        }
    }

    renderChannelList();
}

function saveProject() {
    try {
        localStorage.setItem(projectStorageKey, JSON.stringify(getProjectState()));
        aiStatus.textContent = 'Project saved in this browser.';
    } catch (error) {
        aiStatus.textContent = 'Could not save project. Browser storage is unavailable or full.';
    }
}

function loadProject() {
    try {
        const savedProject = localStorage.getItem(projectStorageKey);
        if (!savedProject) {
            aiStatus.textContent = 'No saved project found in this browser.';
            return;
        }

        applyProjectState(JSON.parse(savedProject));
        aiStatus.textContent = 'Loaded saved project from this browser.';
    } catch (error) {
        aiStatus.textContent = 'Saved project data could not be loaded.';
    }
}

function clearProject() {
    clearPattern();
    aiStatus.textContent = 'Cleared the current pattern.';
}

function exportMidi() {
    const bytes = buildMidiFile();
    const blob = new Blob([new Uint8Array(bytes)], { type: 'audio/midi' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'cs-music-platform-pattern.mid';
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    aiStatus.textContent = 'Exported the current pattern as a MIDI file.';
}

function buildMidiFile() {
    const ticksPerQuarter = 480;
    const ticksPerStep = ticksPerQuarter / 4;
    const events = [];

    events.push({ tick: 0, order: 0, bytes: [0xff, 0x51, 0x03, ...tempoBytes(bpm)] });
    events.push({ tick: 0, order: 0, bytes: [0xff, 0x58, 0x04, 0x04, 0x02, 0x18, 0x08] });

    tracks.forEach((track, rowIndex) => {
        if (track.muted) return;

        for (let step = 0; step < stepsCount; step++) {
            if (gridMatrix[rowIndex][step] !== 1) continue;

            const startTick = step * ticksPerStep;
            const endTick = startTick + ticksPerStep;
            const velocity = Math.max(28, Math.round(track.volume * 112));
            events.push({ tick: startTick, order: 1, bytes: [0x90, track.midi, velocity] });
            events.push({ tick: endTick, order: 2, bytes: [0x80, track.midi, 0] });
        }
    });

    events.sort((a, b) => a.tick - b.tick || a.order - b.order);

    const trackBytes = [];
    let lastTick = 0;
    events.forEach((event) => {
        trackBytes.push(...variableLengthQuantity(event.tick - lastTick), ...event.bytes);
        lastTick = event.tick;
    });
    trackBytes.push(0x00, 0xff, 0x2f, 0x00);

    return [
        ...asciiBytes('MThd'), 0x00, 0x00, 0x00, 0x06, 0x00, 0x00, 0x00, 0x01, ...u16Bytes(ticksPerQuarter),
        ...asciiBytes('MTrk'), ...u32Bytes(trackBytes.length), ...trackBytes
    ];
}

function tempoBytes(currentBpm) {
    const microsecondsPerQuarter = Math.round(60000000 / currentBpm);
    return [
        (microsecondsPerQuarter >> 16) & 0xff,
        (microsecondsPerQuarter >> 8) & 0xff,
        microsecondsPerQuarter & 0xff
    ];
}

function variableLengthQuantity(value) {
    let buffer = value & 0x7f;
    const bytes = [];

    while ((value >>= 7)) {
        buffer <<= 8;
        buffer |= ((value & 0x7f) | 0x80);
    }

    while (true) {
        bytes.push(buffer & 0xff);
        if (buffer & 0x80) {
            buffer >>= 8;
        } else {
            break;
        }
    }

    return bytes;
}

function asciiBytes(text) {
    return [...text].map((char) => char.charCodeAt(0));
}

function u16Bytes(value) {
    return [(value >> 8) & 0xff, value & 0xff];
}

function u32Bytes(value) {
    return [(value >> 24) & 0xff, (value >> 16) & 0xff, (value >> 8) & 0xff, value & 0xff];
}

function ensureAudioGraph() {
    if (!audioCtx) {
        audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        masterGain = audioCtx.createGain();
        masterGain.gain.value = 0.85;
        analyser = audioCtx.createAnalyser();
        analyser.fftSize = 256;
        meterSamples = new Float32Array(analyser.fftSize);
        masterGain.connect(analyser);
        analyser.connect(audioCtx.destination);
    }
}

function playTone(track, startTime) {
    if (!audioCtx || !masterGain || track.muted || track.volume === 0) return;

    const osc = audioCtx.createOscillator();
    const gainNode = audioCtx.createGain();

    osc.connect(gainNode);
    gainNode.connect(masterGain);

    osc.type = track.wave;
    osc.frequency.setValueAtTime(track.frequency, startTime);

    const peakGain = 0.34 * track.volume;
    gainNode.gain.setValueAtTime(0.0001, startTime);
    gainNode.gain.linearRampToValueAtTime(peakGain, startTime + 0.015);
    gainNode.gain.exponentialRampToValueAtTime(0.001, startTime + 0.28);

    osc.start(startTime);
    osc.stop(startTime + 0.3);
    voices.add(osc);
    osc.onended = () => {
        voices.delete(osc);
        osc.disconnect();
        gainNode.disconnect();
    };
}

function nextStep() {
    const secondsPerBeat = 60.0 / bpm;
    const secondsPerStep = secondsPerBeat / 4;
    nextNoteTime += secondsPerStep;
    currentStep = (currentStep + 1) % stepsCount;
}

function scheduleNote(stepNumber, time) {
    tracks.forEach((track, rowIndex) => {
        if (gridMatrix[rowIndex][stepNumber] === 1) {
            playTone(track, time);
        }
    });

    visualEvents.push({ step: stepNumber, time });
}

function drawPlayback() {
    if (!isPlaying) return;
    let event;
    while (visualEvents.length && visualEvents[0].time <= audioCtx.currentTime) {
        event = visualEvents.shift();
    }
    if (event) {
        document.querySelectorAll('.note-btn').forEach((btn) => {
            const isCurrentStep = Number(btn.dataset.step) === event.step;
            btn.classList.toggle('playing', isCurrentStep);
        });
        barDisplay.textContent = `1.${Math.floor(event.step / 4) + 1}.${event.step % 4 + 1}`;
    }
    analyser.getFloatTimeDomainData(meterSamples);
    const peak = meterSamples.reduce((max, sample) => Math.max(max, Math.abs(sample)), 0);
    document.querySelectorAll('.meter-bar').forEach((bar) => {
        bar.style.height = `${Math.min(100, peak * 100)}%`;
    });
    animationId = requestAnimationFrame(drawPlayback);
}

function scheduler() {
    if (!isPlaying) return;
    // Skip overdue subdivisions after a stalled tab instead of replaying them in a burst.
    if (nextNoteTime < audioCtx.currentTime) {
        const duration = 60 / bpm / 4;
        const missed = Math.ceil((audioCtx.currentTime - nextNoteTime) / duration);
        nextNoteTime += missed * duration;
        currentStep = (currentStep + missed) % stepsCount;
    }
    while (nextNoteTime < audioCtx.currentTime + scheduleAheadTime) {
        scheduleNote(currentStep, nextNoteTime);
        nextStep();
    }
    timerId = setTimeout(scheduler, lookahead);
}

function stopPlayback() {
    transportGeneration++;
    starting = false;
    isPlaying = false;
    clearTimeout(timerId);
    cancelAnimationFrame(animationId);
    visualEvents.length = 0;
    voices.forEach((voice) => voice.stop(audioCtx.currentTime));
    voices.clear();
    document.querySelectorAll('.meter-bar').forEach((bar) => { bar.style.height = '0%'; });
    startBtn.textContent = '▶';
    startBtn.classList.remove('playing');
    startBtn.setAttribute('aria-label', 'Start playback');
    startBtn.title = 'Start playback';
    document.querySelectorAll('.note-btn').forEach((btn) => btn.classList.remove('playing'));
    barDisplay.textContent = '1.1.1';
}

bpmSlider.addEventListener('input', () => {
    const restart = isPlaying;
    if (restart) stopPlayback();
    bpm = Number(bpmSlider.value);
    bpmDisplay.textContent = `${bpm} BPM`;
    if (restart) startPlayback();
});

aiGenerateBtn.addEventListener('click', generatePatternWithAI);

saveProjectBtn.addEventListener('click', saveProject);
loadProjectBtn.addEventListener('click', loadProject);
exportMidiBtn.addEventListener('click', exportMidi);
clearProjectBtn.addEventListener('click', clearProject);

async function startPlayback() {
    if (isPlaying || starting) return;
    starting = true;
    const generation = ++transportGeneration;
    try {
        ensureAudioGraph();
        if (audioCtx.state === 'suspended') {
            await audioCtx.resume();
        }
        if (generation !== transportGeneration) return;
        isPlaying = true;
        currentStep = 0;
        nextNoteTime = audioCtx.currentTime + 0.05;
        startBtn.textContent = '■';
        startBtn.classList.add('playing');
        startBtn.setAttribute('aria-label', 'Stop playback');
        startBtn.title = 'Stop playback';
        scheduler();
        drawPlayback();
    } catch (error) {
        stopPlayback();
        aiStatus.textContent = 'Audio could not start. Try playback again.';
    } finally {
        if (generation === transportGeneration) starting = false;
    }
}

startBtn.addEventListener('click', () => {
    if (isPlaying || starting) stopPlayback();
    else startPlayback();
});
