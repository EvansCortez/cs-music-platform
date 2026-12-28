const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

function studio() {
    const elements = new Map();
    const element = () => ({
        value: 'balanced', textContent: '', disabled: false, dataset: {},
        classList: { add() {}, toggle() {}, remove() {} },
        append() {}, appendChild() {}, setAttribute() {}, addEventListener() {},
        querySelector() { return element(); }
    });
    const context = vm.createContext({
        document: {
            getElementById(id) {
                if (!elements.has(id)) elements.set(id, element());
                return elements.get(id);
            },
            createElement: element,
            querySelector: element,
            querySelectorAll: () => []
        },
        localStorage: { setItem() {}, getItem() { return null; } },
        AbortController, setTimeout, clearTimeout,
        fetch: async () => { throw new Error('Offline'); }
    });
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../app.js'), 'utf8'), context);
    return { run: (code) => vm.runInContext(code, context), context, elements };
}

test('session round trip preserves silent tracks and pattern', () => {
    const app = studio();
    app.run('tracks[0].volume = 0; gridMatrix[0][3] = 1; const saved = getProjectState(); tracks[0].volume = 1; clearPattern(); applyProjectState(saved);');
    assert.equal(app.run('tracks[0].volume'), 0);
    assert.equal(app.run('gridMatrix[0][3]'), 1);
});

test('invalid sessions leave current state intact', () => {
    const app = studio();
    app.run('const bad = getProjectState(); bad.bpm = 160; bad.grid[0][0] = 2;');
    assert.throws(() => app.run('applyProjectState(bad)'));
    assert.equal(app.run('bpm'), 120);
    assert.equal(app.run('gridMatrix[0][0]'), 0);
});

test('storage failures are reported', () => {
    const app = studio();
    app.context.localStorage.setItem = () => { throw new Error('Full'); };
    app.run('saveProject()');
    assert.match(app.elements.get('ai-status').textContent, /Could not save/);
});

test('invalid backend response falls back and releases generate control', async () => {
    const app = studio();
    app.context.fetch = async () => ({ ok: true, json: async () => ({ grid: [] }) });
    await app.run('generatePatternWithAI()');
    assert.equal(app.elements.get('ai-generate-btn').disabled, false);
    assert.match(app.elements.get('ai-status').textContent, /locally/);
    app.run('validateGrid(gridMatrix)');
});

test('playhead waits until scheduled audio time', () => {
    const app = studio();
    app.context.requestAnimationFrame = () => 1;
    app.run('audioCtx = { currentTime: 0 }; analyser = { getFloatTimeDomainData() {} }; meterSamples = new Float32Array(2); isPlaying = true; scheduleNote(5, 0.1); drawPlayback();');
    assert.equal(app.run('visualEvents.length'), 1);
    app.run('audioCtx.currentTime = 0.1; drawPlayback()');
    assert.equal(app.elements.get('bar-display').textContent, '1.2.2');
    assert.equal(app.run('visualEvents.length'), 0);
});

test('stop cancels future voices and clears visual queue', () => {
    const app = studio();
    app.context.cancelAnimationFrame = () => {};
    app.run('audioCtx = { currentTime: 2 }; let stoppedAt; voices.add({ stop(time) { stoppedAt = time; } }); visualEvents.push({ step: 3, time: 3 }); isPlaying = true; stopPlayback();');
    assert.equal(app.run('stoppedAt'), 2);
    assert.equal(app.run('voices.size + visualEvents.length'), 0);
    assert.equal(app.run('isPlaying'), false);
});

test('stalled scheduler skips old subdivisions', () => {
    const app = studio();
    app.run('audioCtx = { currentTime: 1 }; isPlaying = true; nextNoteTime = 0; scheduler(); clearTimeout(timerId);');
    assert.equal(app.run('visualEvents.length'), 1);
    assert.equal(app.run('visualEvents[0].time'), 1);
    assert.equal(app.run('visualEvents[0].step'), 8);
});
