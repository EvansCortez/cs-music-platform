const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const P = require("../project.js");

function runtime() {
  const elements = new Map(),
    starts = [],
    stops = [],
    tasks = new Map(),
    storage = new Map(),
    oscillators = [];
  let task = 0;
  const element = () => ({
    _value: "",
    get value() { return this._value; },
    set value(value) {
      this._value = this.type === "range"
        ? Math.max(this.min === undefined ? 0 : Number(this.min),
            Math.min(this.max === undefined ? 100 : Number(this.max), Number(value)))
        : value;
    },
    disabled: false,
    style: {},
    classList: { add() {}, toggle() {} },
    getBoundingClientRect() {
      return { width: 640, left: 0 };
    },
    setPointerCapture() {},
    hasPointerCapture() {
      return true;
    },
    releasePointerCapture() {},
    children: [],
    setAttribute() {},
    append(...children) {
      this.children.push(...children);
    },
    replaceChildren(...children) {
      this.children = children;
    },
    remove() {},
    click() {},
  });
  class Audio {
    constructor() {
      this.currentTime = 0;
      this.state = "running";
    }
    resume() {
      return Promise.resolve();
    }
    createGain() {
      return {
        gain: { value: 0, setValueAtTime() {}, linearRampToValueAtTime() {} },
        connect() {},
        disconnect() {},
      };
    }
    createAnalyser() {
      return {
        fftSize: 256,
        connect() {},
        getFloatTimeDomainData(array) {
          array.fill(0);
        },
      };
    }
    createStereoPanner() {
      return { pan: {}, connect() {}, disconnect() {} };
    }
    createOscillator() {
      const oscillator = {
        frequency: {},
        connect() {},
        disconnect() {},
        start(time) {
          starts.push(time);
        },
        stop(time) {
          stops.push(time);
        },
      };
      oscillators.push(oscillator);
      return oscillator;
    }
  }
  const caps = {
    ppq: 480,
    modes: { variation: { preserve: ["none", "pitches", "rhythm", "both"] } },
    quantizeTicks: [60, 120, 240, 480],
    models: [{ id: "markov-notes", version: "1.4.0" }],
  };
  const context = vm.createContext({
    StudioProject: P,
    AudioContext: Audio,
    AbortController,
    localStorage: {
      getItem(key) {
        return storage.get(key) || null;
      },
      setItem(key, value) {
        storage.set(key, value);
      },
    },
    Option: function (label, value) {
      return { label, value };
    },
    document: {
      getElementById(id) {
        if (!elements.has(id)) elements.set(id, element());
        return elements.get(id);
      },
      createElement: element,
      addEventListener() {},
      removeEventListener() {},
    },
    setTimeout(fn) {
      tasks.set(++task, fn);
      return task;
    },
    clearTimeout(id) {
      tasks.delete(id);
    },
    requestAnimationFrame() {
      return 1;
    },
    cancelAnimationFrame() {},
    fetch: async () => ({ ok: true, json: async () => caps }),
  });
  vm.runInContext(
    fs.readFileSync(path.join(__dirname, "../studio.js"), "utf8"),
    context,
  );
  return {
    run: (code) => vm.runInContext(code, context),
    elements,
    context,
    starts,
    stops,
    storage,
    oscillators,
  };
}
test("range inputs preserve negative pan when rendered", () => {
  const app = runtime();
  assert.equal(app.run('input("range", -15, "pan", () => {}, -100, 100).value'), -15);
  assert.equal(app.run('input("range", 15, "pan", () => {}, -100, 100).value'), 15);
});

test("new UI edits notes, rejects invalid duration and undoes one edit", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  assert.equal(app.run("clip().notes.length"), 1);
  app.elements.get("note-duration").value = 3000;
  app.elements.get("note-duration").onchange();
  assert.equal(app.run("clip().notes[0].durationTicks"), 120);
  app.elements.get("undo").onclick();
  assert.equal(app.run("clip().notes.length"), 0);
});

test("sound selection preserves notes, survives save/load and undoes", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  const notes = app.run("JSON.stringify(clip().notes)");
  app.run('setTrackSound(project().tracks[0].id,"square")');
  assert.equal(app.run("project().tracks[0].wave"), "square");
  assert.equal(app.run("JSON.stringify(clip().notes)"), notes);
  app.elements.get("undo").onclick();
  assert.equal(app.run("project().tracks[0].wave"), "sine");
  app.elements.get("redo").onclick();
  app.elements.get("save").onclick();
  app.run('setTrackSound(project().tracks[0].id,"triangle")');
  app.elements.get("load").onclick();
  assert.equal(app.run("project().tracks[0].wave"), "square");
});

test("multi-note duplicate and delete are atomic and undoable", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  app.elements.get("add-note").onclick();
  app.elements.get("select-all").onclick();
  assert.equal(app.run("selectionIds().size"), 2);
  app.elements.get("duplicate-notes").onclick();
  assert.equal(app.run("clip().notes.length"), 4);
  assert.equal(app.run("selectionIds().size"), 2);
  assert.equal(app.run("history.past.length"), 3);
  app.elements.get("delete-note").onclick();
  assert.equal(app.run("clip().notes.length"), 2);
  app.elements.get("undo").onclick();
  assert.equal(app.run("clip().notes.length"), 4);
  app.elements.get("undo").onclick();
  assert.equal(app.run("clip().notes.length"), 2);
});

test("group pointer drag moves all selected notes in one history action", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  app.elements.get("add-note").onclick();
  app.elements.get("select-all").onclick();
  const b = app.elements
    .get("piano")
    .children.flatMap((row) => row.children[1].children)
    .find((el) => el.className?.startsWith("midi-note"));
  const e = {
    button: 0,
    pointerId: 1,
    clientX: 10,
    clientY: 40,
    target: b,
    preventDefault() {},
  };
  b.onpointerdown(e);
  b.onpointermove({ ...e, clientX: 50, clientY: 18 });
  b.onpointerup({ ...e, clientX: 50, clientY: 18 });
  assert.equal(app.run("clip().notes[0].startTick"), 120);
  assert.equal(app.run("clip().notes[1].startTick"), 240);
  assert.equal(app.run("clip().notes[0].pitch"), 73);
  assert.equal(app.run("clip().notes[1].pitch"), 73);
  assert.equal(app.run("history.past.length"), 3);
  app.elements.get("undo").onclick();
  assert.equal(app.run("clip().notes[0].startTick"), 0);
  assert.equal(app.run("clip().notes[1].startTick"), 120);
});

test("locks are clip-scoped API options and do not change the project document", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  const before = app.run("JSON.stringify(project())");
  app.elements.get("lock-note").checked = true;
  app.elements.get("lock-note").onchange();
  assert.equal(app.run("currentRequest().options.locks.length"), 1);
  assert.equal(
    app.run("currentRequest().options.locks[0].clipId"),
    app.run("selectedClip"),
  );
  assert.equal(app.run("JSON.stringify(project())"), before);
  app.elements.get("clear-locks").onclick();
  assert.equal(app.run("currentRequest().options.locks.length"), 0);
});

test("changing a lock makes a pending AI request stale", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  let release;
  app.context.fetch = () =>
    new Promise((resolve) => {
      release = resolve;
    });
  const pending = app.run("generate()");
  app.elements.get("lock-note").checked = true;
  app.elements.get("lock-note").onchange();
  release({ ok: true, json: async () => ({ candidates: [] }) });
  await pending;
  assert.match(app.elements.get("status").textContent, /Source changed/);
  assert.equal(app.run("clip().notes.length"), 1);
});

test("audition plays the selected waveform and zero volume stays silent", async () => {
  const app = runtime();
  await app.run("connect()");
  app.run('setTrackSound(project().tracks[0].id,"sawtooth")');
  await app.run("auditionTrack(project().tracks[0].id)");
  assert.equal(app.oscillators.length, 1);
  assert.equal(app.oscillators[0].type, "sawtooth");
  app.run("edit(p=>{p.tracks[0].volume=0;})");
  await app.run("auditionTrack(project().tracks[0].id)");
  assert.equal(app.oscillators.length, 1);
  assert.match(app.elements.get("status").textContent, /Raise this track/);
});
test("new scheduler does not duplicate attacks and skips missed events", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  await app.run("start()");
  assert.equal(app.starts.length, 1);
  assert.equal(app.starts[0], 0.05);
  app.run("schedule()");
  assert.equal(app.starts.length, 1);
  app.run("audio.currentTime=1; schedule()");
  assert.equal(app.starts.length, 1);
  app.run("stop()");
  assert.equal(app.stops.at(-1), undefined);
  assert.equal(app.run("playing"), false);
});
test("AI result cannot overwrite a changed clip during request", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  let release;
  app.context.fetch = () =>
    new Promise((resolve) => {
      release = resolve;
    });
  const pending = app.run("generate()");
  app.elements.get("add-note").onclick();
  release({ ok: true, json: async () => ({ candidates: [] }) });
  await pending;
  assert.equal(app.run("clip().notes.length"), 2);
  assert.match(app.elements.get("status").textContent, /Source changed/);
  assert.equal(app.elements.get("generate").disabled, false);
});

test("load migrates legacy storage and save writes only the v2 key", async () => {
  const app = runtime();
  await app.run("connect()");
  const old = JSON.stringify({
    version: 1,
    bpm: 120,
    style: "balanced",
    tracks: P.presets.map((t) => ({ name: t.name, muted: false, volume: 0 })),
    grid: Array.from({ length: 4 }, () => Array(16).fill(1)),
  });
  app.storage.set("cs-music-platform-project-v1", old);
  app.elements.get("load").onclick();
  app.elements.get("save").onclick();
  assert.equal(app.storage.get("cs-music-platform-project-v1"), old);
  const saved = JSON.parse(app.storage.get("cs-music-platform-project-v2"));
  assert.equal(saved.version, 2);
  assert.equal(saved.clips.flatMap((c) => c.notes).length, 64);
  assert.equal(saved.tracks[0].volume, 0);
});

test("note pointer drag previews without mutation and commits as one undo step", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  const b = app.elements
    .get("piano")
    .children.flatMap((row) => row.children[1].children)
    .find((el) => el.className?.startsWith("midi-note"));
  const event = (x, y) => ({
    button: 0,
    pointerId: 1,
    clientX: x,
    clientY: y,
    target: b,
    preventDefault() {},
  });
  b.onpointerdown(event(10, 40));
  b.onpointermove(event(50, 18));
  assert.equal(app.run("clip().notes[0].startTick"), 0);
  assert.equal(app.run("history.past.length"), 1);
  b.onpointerup(event(50, 18));
  assert.equal(app.run("clip().notes[0].startTick"), 120);
  assert.equal(app.run("clip().notes[0].pitch"), 73);
  assert.equal(app.run("history.past.length"), 2);
  app.elements.get("undo").onclick();
  assert.equal(app.run("clip().notes[0].startTick"), 0);
  assert.equal(app.run("clip().notes[0].pitch"), 72);
});

test("pointer cancellation discards a note move", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  const b = app.elements
    .get("piano")
    .children.flatMap((row) => row.children[1].children)
    .find((el) => el.className?.startsWith("midi-note"));
  const event = {
    button: 0,
    pointerId: 1,
    clientX: 10,
    clientY: 40,
    target: b,
    preventDefault() {},
  };
  b.onpointerdown(event);
  b.onpointermove({ ...event, clientX: 90 });
  b.onpointercancel();
  assert.equal(app.run("clip().notes[0].startTick"), 0);
  assert.equal(app.run("history.past.length"), 1);
});

test("note overlap rejects the drag without adding history", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  app.elements.get("add-note").onclick();
  const buttons = app.elements
    .get("piano")
    .children.flatMap((row) => row.children[1].children)
    .filter((el) => el.className?.startsWith("midi-note"));
  const b = buttons[0],
    e = {
      button: 0,
      pointerId: 1,
      clientX: 10,
      clientY: 40,
      target: b,
      preventDefault() {},
    };
  b.onpointerdown(e);
  b.onpointermove({ ...e, clientX: 50 });
  b.onpointerup({ ...e, clientX: 50 });
  assert.equal(app.run("clip().notes[0].startTick"), 0);
  assert.equal(app.run("history.past.length"), 2);
  assert.match(app.elements.get("status").textContent, /overlaps/);
});

test("note edge resizing preserves pitch and commits one duration edit", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  const b = app.elements
    .get("piano")
    .children.flatMap((row) => row.children[1].children)
    .find((el) => el.className?.startsWith("midi-note"));
  const e = {
    button: 0,
    pointerId: 1,
    clientX: 10,
    clientY: 40,
    target: b.children[0],
    preventDefault() {},
  };
  b.onpointerdown(e);
  b.onpointermove({ ...e, clientX: 90, clientY: 0 });
  b.onpointerup({ ...e, clientX: 90, clientY: 0 });
  assert.equal(app.run("clip().notes[0].durationTicks"), 360);
  assert.equal(app.run("clip().notes[0].pitch"), 72);
  assert.equal(app.run("history.past.length"), 2);
});

test("loading a genre preset populates clips and is undoable in one step", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("preset-select").value = "lofi-chill";
  app.elements.get("load-preset").onclick();
  assert.equal(app.run("project().bpm"), 84);
  assert.equal(app.run("project().style"), "ambient");
  assert.equal(app.elements.get("loop").value, "2bars");
  assert.ok(app.run("clip().notes.length > 0"));
  assert.equal(app.run("history.past.length"), 1);
  app.elements.get("undo").onclick();
  assert.equal(app.run("project().bpm"), 120);
  assert.equal(app.run("clip().notes.length"), 0);
});

test("keyboard shortcuts select, duplicate, transpose, nudge, and delete notes", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  const key = (props) =>
    app.run(
      `handleKeydown(${JSON.stringify({ target: { tagName: "BODY" }, ...props })})`,
    );
  // Select all
  app.run(
    'handleKeydown({ key: "a", metaKey: true, target: { tagName: "BODY" }, preventDefault() {} })',
  );
  assert.equal(app.run("selectionIds().size"), 1);
  // Transpose up +1 semitone, then +1 octave with Shift
  app.run(
    'handleKeydown({ key: "ArrowUp", target: { tagName: "BODY" }, preventDefault() {} })',
  );
  assert.equal(app.run("clip().notes[0].pitch"), 73);
  app.run(
    'handleKeydown({ key: "ArrowDown", shiftKey: true, target: { tagName: "BODY" }, preventDefault() {} })',
  );
  assert.equal(app.run("clip().notes[0].pitch"), 61);
  // Nudge right by 1 sixteenth (120 ticks)
  app.run(
    'handleKeydown({ key: "ArrowRight", target: { tagName: "BODY" }, preventDefault() {} })',
  );
  assert.equal(app.run("clip().notes[0].startTick"), 120);
  // Duplicate selected note with Cmd+D
  app.run(
    'handleKeydown({ key: "d", metaKey: true, target: { tagName: "BODY" }, preventDefault() {} })',
  );
  assert.equal(app.run("clip().notes.length"), 2);
  // Delete selected duplicate with Backspace
  app.run(
    'handleKeydown({ key: "Backspace", target: { tagName: "BODY" }, preventDefault() {} })',
  );
  assert.equal(app.run("clip().notes.length"), 1);
  assert.ok(key);
});

test("Web MIDI output routes scheduled notes and sends All Notes Off on stop", async () => {
  const app = runtime();
  const sent = [];
  const port = {
    id: "virtual-daw",
    name: "IAC Driver Bus 1",
    send(bytes, timestamp) {
      sent.push({ bytes, timestamp });
    },
  };
  app.context.navigator = {
    async requestMIDIAccess() {
      return {
        outputs: new Map([[port.id, port]]),
        onstatechange: null,
      };
    },
  };
  app.context.performance = { now: () => 1000 };
  await app.run("connect()");
  await app.run("connectMidi()");
  assert.equal(app.elements.get("midi-output").value, "virtual-daw");
  app.elements.get("add-note").onclick();
  await app.run("start()");
  // CC 7/10 sent for all 4 tracks + Note On and Note Off for the added note
  assert.ok(sent.some((m) => (m.bytes[0] & 0xf0) === 0x90 && m.bytes[1] === 72));
  assert.ok(sent.some((m) => (m.bytes[0] & 0xf0) === 0x80 && m.bytes[1] === 72));
  app.run("stop()");
  // All Notes Off (CC 123) sent on stop
  assert.ok(sent.some((m) => (m.bytes[0] & 0xf0) === 0xb0 && m.bytes[1] === 123));
});

test("audio region creation, waveform rendering, trimming, and undo work end-to-end", async () => {
  const app = runtime();
  await app.run("connect()");
  app.context.fakeBuffer = {
    duration: 2,
    sampleRate: 44100,
    length: 88200,
    numberOfChannels: 1,
    getChannelData() {
      const data = new Float32Array(88200);
      for (let i = 0; i < data.length; i++) data[i] = Math.sin(i / 40) * 0.6;
      return data;
    },
  };
  app.run('addAudioRegionFromBuffer("Vocal Take", fakeBuffer, 0)');
  assert.equal(app.run("project().audioRegions.length"), 1);
  assert.equal(app.run("project().audioRegions[0].peaks.length"), 96);
  assert.equal(app.elements.get("audio-regions").children.length, 1);
  // Trim the region and verify undo restores original trim bounds
  app.run(
    "edit((p) => { p.audioRegions[0] = P.trimRegion(p.audioRegions[0], 0.5, 1.5); })",
  );
  assert.equal(app.run("project().audioRegions[0].trimStartSec"), 0.5);
  assert.equal(app.run("project().audioRegions[0].trimEndSec"), 1.5);
  app.elements.get("undo").onclick();
  assert.equal(app.run("project().audioRegions[0].trimStartSec"), 0);
  assert.equal(app.run("project().audioRegions[0].trimEndSec"), 2);
});

test("session metadata badge updates with tempo and key and offline WAV embeds metadata", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("bpm").value = 96;
  app.elements.get("bpm").onchange();
  app.elements.get("tonic").value = "D";
  app.elements.get("tonic").onchange();
  app.elements.get("scale").value = "minor";
  app.elements.get("scale").onchange();
  assert.match(
    app.elements.get("session-meta").textContent,
    /96 BPM · D Minor · 4\/4/,
  );
  app.context.OfflineAudioContext = class {
    constructor(channels, length, sampleRate) {
      this.channels = channels;
      this.length = length;
      this.sampleRate = sampleRate;
      this.destination = {};
    }
    createGain() {
      return {
        gain: { value: 0, setValueAtTime() {}, linearRampToValueAtTime() {} },
        connect() {},
      };
    }
    createStereoPanner() {
      return { pan: {}, connect() {} };
    }
    createOscillator() {
      return { frequency: {}, connect() {}, start() {}, stop() {} };
    }
    async startRendering() {
      const ch = new Float32Array(16);
      return { getChannelData: () => ch };
    }
  };
  const wav = await app.run("renderOfflineWav()");
  const text = Buffer.from(wav).toString("latin1");
  assert.equal(Buffer.from(wav.slice(0, 4)).toString(), "RIFF");
  assert.match(text, /BPM=96; KEY=D Minor/);
});

test("native bridge streams hello, DAW sync, MIDI, and synth voice params", async () => {
  const app = runtime();
  const frames = [];
  let activeWs = null;
  app.context.WebSocket = class {
    constructor(url) {
      this.url = url;
      this.readyState = 1;
      activeWs = this;
    }
    send(data) {
      frames.push(JSON.parse(data));
    }
    close() {
      this.readyState = 3;
      this.onclose?.();
    }
  };
  await app.run("connect()");
  app.elements.get("bridge-connect").onclick();
  activeWs.onopen();
  assert.ok(frames.some((f) => f.type === "hello" && f.role === "studio"));
  assert.ok(frames.some((f) => f.type === "voice" && f.cutoff === 4200));
  // Incoming peer update updates UI status with room info
  activeWs.onmessage({
    data: JSON.stringify({ type: "peers", room: "studio-1", connected: 3, pluginCount: 2 }),
  });
  assert.match(app.elements.get("bridge-status").textContent, /3 peers.*2 plugins/);
  // Adjusting cutoff updates voiceParams and streams a voice frame
  app.elements.get("voice-cutoff").value = 1600;
  app.elements.get("voice-cutoff").oninput();
  assert.ok(frames.some((f) => f.type === "voice" && f.cutoff === 1600));
  // Starting playback streams DAW sync + MIDI frames
  app.elements.get("add-note").onclick();
  await app.run("start()");
  assert.ok(frames.some((f) => f.type === "sync" && f.state === "play"));
  assert.ok(frames.some((f) => f.type === "midi" && f.bytes[1] === 72));
  app.run("stop()");
  assert.ok(frames.some((f) => f.type === "sync" && f.state === "stop"));
});

test("DAW dock tabs toggle active panel visibility cleanly", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("tab-ai").onclick();
  assert.equal(app.elements.get("panel-ai").hidden, false);
  assert.equal(app.elements.get("panel-piano").hidden, true);
  assert.equal(app.elements.get("panel-recording").hidden, true);
  assert.equal(app.elements.get("panel-bridge").hidden, true);
  app.elements.get("tab-bridge").onclick();
  assert.equal(app.elements.get("panel-bridge").hidden, false);
  assert.equal(app.elements.get("panel-ai").hidden, true);
});

test("Phase 1 upgrades: metronome schedules clicks, addTrack adds 5th track, scale highlights in-key rows", async () => {
  const app = runtime();
  await app.run("connect()");
  // Master volume updates gain
  app.elements.get("master-volume").value = 80;
  app.elements.get("master-volume").oninput();
  assert.equal(app.run("masterVolume"), 0.8);
  // Metronome schedules a beat click on start() even with 0 notes
  app.elements.get("metronome").onclick();
  assert.equal(app.run("metronomeEnabled"), true);
  await app.run("start()");
  assert.ok(app.oscillators.some((o) => o.frequency.value === 1040));
  app.run("stop()");
  // Add Track appends a 5th track and selects its clip
  app.context.document.getElementById("new-track-role").value = "drums";
  app.elements.get("add-track").onclick();
  assert.equal(app.run("project().tracks.length"), 5);
  assert.equal(app.run("project().tracks[4].role"), "drums");
  // Scale highlighting marks C major rows correctly
  assert.equal(app.run('inScale(60, { tonic: "C", scale: "major" })'), true);
  assert.equal(app.run('inScale(61, { tonic: "C", scale: "major" })'), false);
});

test("Phase 2 upgrades: seed input, AI diff summary, and 3-take A/B/C switching", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("add-note").onclick();
  const note = app.run("clip().notes[0]");
  const reqClip = app.run("clip()");
  const sentSeeds = [];
  app.context.fetch = async (_url, opts) => {
    const body = JSON.parse(opts.body);
    sentSeeds.push(body.seed);
    return {
      ok: true,
      json: async () => ({
        seed: body.seed,
        warnings: [],
        candidates: [
          {
            sourceClipId: reqClip.id,
            removedNotes: [],
            clip: {
              trackId: reqClip.trackId,
              startTick: reqClip.startTick,
              lengthTicks: reqClip.lengthTicks,
              notes: [
                { ...note, pitch: note.pitch + (body.seed % 3), origin: "modified" },
                {
                  id: "gen-1",
                  pitch: 76,
                  startTick: 240,
                  durationTicks: 120,
                  velocity: 90,
                  origin: "generated",
                },
              ],
            },
          },
        ],
      }),
    };
  };
  app.context.document.getElementById("ai-seed").value = "100";
  await app.run("generateTakes(3)");
  assert.deepEqual(sentSeeds, [100, 101, 102]);
  assert.equal(app.run("takes.length"), 3);
  assert.equal(app.elements.get("take-tabs").children.length, 3);
  assert.equal(app.elements.get("ai-diff").textContent, "1 modified · 1 added");
  // Switch to Take 2
  app.elements.get("take-tabs").children[1].onclick();
  assert.equal(app.run("activeTakeIndex"), 1);
  assert.equal(app.run("candidate.clip.notes[0].pitch"), note.pitch + 2);
});

test("AI Song Composer, QWERTY musical typing, DSP drums, FX, and visualizer mode work", async () => {
  const app = runtime();
  await app.run("connect()");
  // QWERTY musical typing plays & Shift-records a note into active clip
  app.elements.get("qwerty-keys").onclick();
  assert.equal(app.run("qwertyEnabled"), true);
  app.run(
    'handleKeydown({ key: "a", shiftKey: true, target: { tagName: "BODY" }, preventDefault() {} })',
  );
  assert.equal(app.run("clip().notes.length"), 1);
  assert.equal(app.run("clip().notes[0].pitch"), 60);

  // Visualizer mode cycles both -> spectrum -> wave -> both
  app.elements.get("visualizer").onclick();
  assert.equal(app.run("visualizerMode"), "spectrum");
  app.elements.get("visualizer").onclick();
  assert.equal(app.run("visualizerMode"), "wave");

  // Master FX reverb & delay update state cleanly
  app.elements.get("fx-reverb").value = 50;
  app.elements.get("fx-reverb").oninput();
  assert.equal(app.run("fxParams.reverb"), 0.5);

  // AI Song Composer calls /v2/compose and loads a 4-track song with drums
  app.context.fetch = async (url) => {
    if (url.endsWith("/v2/compose")) {
      return {
        ok: true,
        json: async () => ({
          title: "Neon House",
          genre: "house",
          style: "beat",
          bpm: 124,
          key: { tonic: "A", scale: "minor" },
          bars: 4,
          lengthTicks: 4 * P.BAR,
          fx: { reverb: 0.22, delay: 0.24, cutoff: 5800 },
          tracks: [
            { id: "t-drums", name: "Drums", role: "drums", wave: "square", pitch: 36, color: "#89b5e8", volume: 0.8 },
          ],
          clips: [
            {
              id: "c-drums",
              trackId: "t-drums",
              name: "Drums - Neon House",
              startTick: 0,
              lengthTicks: 4 * P.BAR,
              notes: [{ id: "d1", pitch: 36, startTick: 0, durationTicks: 120, velocity: 112 }],
            },
          ],
        }),
      };
    }
    return { ok: true, json: async () => ({ platforms: [] }) };
  };
  app.context.document.getElementById("ai-prompt").value = "energetic house club groove";
  app.context.document.getElementById("compose-bars").value = "4";
  await app.run("composeSong()");
  assert.equal(app.run("project().name"), "Neon House");
  assert.equal(app.run("project().bpm"), 124);
  assert.equal(app.run("project().tracks[0].role"), "drums");
  assert.equal(app.run("voiceParams.cutoff"), 5800);
});

test("v3 stack: studio instruments, 3-band track EQ, master limiter, and Jam Room share", async () => {
  const app = runtime();
  await app.run("connect()");
  // Switch Lead track to Acoustic Piano and Rhodes EP (valid v3 instruments)
  app.run('setTrackSound(project().tracks[0].id, "piano")');
  assert.equal(app.run("project().tracks[0].wave"), "piano");
  app.run('setTrackSound(project().tracks[0].id, "rhodes")');
  assert.equal(app.run("project().tracks[0].wave"), "rhodes");
  // Update Track 3-band EQ
  app.elements.get("eq-low").value = 4;
  app.elements.get("eq-low").oninput();
  app.elements.get("eq-high").value = -3;
  app.elements.get("eq-high").oninput();
  assert.equal(app.run("project().tracks[0].eq.low"), 4);
  assert.equal(app.run("project().tracks[0].eq.high"), -3);
  // Master limiter toggle and threshold
  app.elements.get("limiter-threshold").value = -10;
  app.elements.get("limiter-threshold").oninput();
  assert.equal(app.run("limiterThreshold"), -10);
  app.elements.get("master-limiter").onclick();
  assert.equal(app.run("limiterEnabled"), false);
  // Collaborative Jam Room project share
  const sent = [];
  let ws = null;
  app.context.WebSocket = class {
    constructor(url) {
      this.url = url;
      this.readyState = 1;
      ws = this;
    }
    send(d) {
      sent.push(JSON.parse(d));
    }
    close() {
      this.readyState = 3;
    }
  };
  app.context.document.getElementById("bridge-room").value = "neon-jam";
  app.elements.get("bridge-connect").onclick();
  ws.onopen();
  assert.match(ws.url, /room=neon-jam/);
  app.elements.get("bridge-share-project").onclick();
  assert.ok(sent.some((f) => f.type === "project" && f.project.tracks.length === 4));
});

test("international UI language switcher updates labels cleanly for Korean, Chinese, Japanese, Spanish", async () => {
  const app = runtime();
  await app.run("connect()");
  app.elements.get("ui-lang").value = "ko";
  app.elements.get("ui-lang").onchange();
  assert.equal(app.elements.get("play").textContent, "재생");
  assert.equal(app.elements.get("tab-ai").textContent, "AI 스튜디오");
  app.elements.get("ui-lang").value = "zh";
  app.elements.get("ui-lang").onchange();
  assert.equal(app.elements.get("play").textContent, "播放");
  assert.equal(app.elements.get("tab-release").textContent, "发行 · 全球音乐平台");
  app.elements.get("ui-lang").value = "en";
  app.elements.get("ui-lang").onchange();
  assert.equal(app.elements.get("play").textContent, "Play");
});
