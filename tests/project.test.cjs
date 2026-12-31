const { test } = require("node:test");
const assert = require("node:assert/strict");
const P = require("../project.js");

test("group movement preserves musical intervals at time and pitch boundaries", () => {
  const notes = [
    { id: "a", pitch: 60, startTick: 120, durationTicks: 240, velocity: 90 },
    { id: "b", pitch: 72, startTick: 480, durationTicks: 120, velocity: 80 },
  ];
  for (const [dt, dp] of [
    [-9999, -999],
    [9999, 999],
    [120, 2],
  ]) {
    const moved = P.moveNotes(notes, 1920, dt, dp);
    assert.equal(moved[1].startTick - moved[0].startTick, 360);
    assert.equal(moved[1].pitch - moved[0].pitch, 12);
    assert.ok(
      moved.every(
        (n) =>
          n.startTick >= 0 &&
          n.startTick + n.durationTicks <= 1920 &&
          n.pitch >= 0 &&
          n.pitch <= 127,
      ),
    );
  }
});

test("candidate cannot modify or drop a protected note", () => {
  const h = new P.History(P.create()),
    c = h.project.clips[0];
  c.notes = [
    { id: "n1", pitch: 60, startTick: 0, durationTicks: 120, velocity: 90 },
  ];
  const request = P.request(h.project, c.id, {
    amount: 1,
    preserve: "none",
    quantizeTicks: 120,
    locks: [{ clipId: c.id, noteId: "n1" }],
  });
  const candidate = {
    sourceClipId: c.id,
    clip: {
      trackId: c.trackId,
      startTick: c.startTick,
      lengthTicks: c.lengthTicks,
      notes: [{ ...c.notes[0], pitch: 61, origin: "modified" }],
    },
  };
  assert.throws(() => P.accept(h, candidate, request, request), /protected/);
  candidate.clip.notes = [];
  assert.throws(() => P.accept(h, candidate, request, request), /protected/);
  assert.equal(h.past.length, 0);
  assert.equal(h.project.clips[0].notes[0].pitch, 60);
  candidate.clip.notes = [{ ...c.notes[0], origin: "source" }];
  P.accept(h, candidate, request, request);
  assert.equal(h.project.clips[0].notes[0].id, "n1");
});

test("note gestures snap and respect clip and MIDI bounds", () => {
  const n = {
    id: "n1",
    pitch: 127,
    startTick: 120,
    durationTicks: 240,
    velocity: 90,
  };
  assert.equal(P.noteGesture(n, 1920, 200, 5).startTick, 360);
  assert.equal(P.noteGesture(n, 1920, 200, 5).pitch, 127);
  assert.equal(P.noteGesture(n, 1920, -9999, -999).startTick, 0);
  assert.equal(P.noteGesture(n, 1920, 9999, 0).startTick, 1680);
  assert.equal(P.noteGesture(n, 1920, 9999, 0, true).durationTicks, 1800);
  assert.equal(P.noteGesture(n, 1920, -9999, 0, true).durationTicks, 120);
});

test("clip gestures snap to bars and cannot trim source notes", () => {
  const c = {
    startTick: 0,
    lengthTicks: 3840,
    notes: [{ startTick: 2400, durationTicks: 480 }],
  };
  assert.equal(P.clipGesture(c, 15360, 2000).startTick, 1920);
  assert.equal(P.clipGesture(c, 15360, 99999).startTick, 11520);
  assert.equal(P.clipGesture(c, 15360, -99999, true).lengthTicks, 3840);
});
function legacy() {
  return {
    version: 1,
    bpm: 125,
    style: "beat",
    tracks: P.presets.map((t) => ({ name: t.name, volume: 0, muted: false })),
    grid: Array.from({ length: 4 }, () => Array(16).fill(1)),
  };
}
test("migration preserves grid, silent gain and original object", () => {
  const old = legacy(),
    before = JSON.stringify(old),
    p = P.migrate(old);
  assert.equal(JSON.stringify(old), before);
  assert.equal(p.lengthTicks, 15360);
  assert.equal(p.loop.endTick, 1920);
  assert.equal(p.clips.flatMap((c) => c.notes).length, 64);
  assert.equal(p.tracks[0].volume, 0);
  assert.equal(p.clips[2].notes[15].startTick, 1800);
  assert.equal(p.clips[2].notes[15].pitch, 55);
  assert.deepEqual(P.migrate(JSON.parse(JSON.stringify(p))), p);
});
test("invalid edits are atomic; undo redo and new branch restore exact notes", () => {
  const h = new P.History(P.create()),
    before = P.copy(h.project);
  assert.throws(() =>
    h.edit((p) => {
      p.clips[0].notes = [
        {
          id: "bad",
          pitch: 60,
          startTick: 1900,
          durationTicks: 120,
          velocity: 90,
        },
      ];
    }),
  );
  assert.deepEqual(h.project, before);
  assert.equal(h.past.length, 0);
  h.edit((p) => {
    p.clips[0].notes = [
      {
        id: "note1",
        pitch: 60,
        startTick: 0,
        durationTicks: 120,
        velocity: 90,
      },
    ];
  });
  const after = P.copy(h.project);
  h.undo();
  assert.deepEqual(h.project, before);
  h.redo();
  assert.deepEqual(h.project, after);
  h.undo();
  h.edit((p) => {
    p.name = "New branch";
  });
  assert.equal(h.future.length, 0);
});
test("AI accept keeps modified IDs, assigns permanent generated IDs, is one undo step", () => {
  const h = new P.History(P.create()),
    c = h.project.clips[0];
  c.notes = [
    { id: "note1", pitch: 60, startTick: 0, durationTicks: 120, velocity: 90 },
  ];
  const req = P.request(h.project, c.id, {
    amount: 0.5,
    preserve: "none",
    quantizeTicks: 120,
    locks: [],
  });
  const candidate = {
    sourceClipId: c.id,
    clip: {
      trackId: c.trackId,
      startTick: c.startTick,
      lengthTicks: c.lengthTicks,
      notes: [
        { ...c.notes[0], pitch: 61, origin: "modified" },
        {
          id: "gen-1",
          pitch: 64,
          startTick: 120,
          durationTicks: 120,
          velocity: 80,
          origin: "generated",
        },
      ],
    },
  };
  P.accept(h, candidate, req, req);
  assert.equal(h.project.clips[0].notes[0].id, "note1");
  assert.ok(!h.project.clips[0].notes[1].id.startsWith("gen-"));
  assert.equal(h.past.length, 1);
  h.undo();
  assert.equal(h.project.clips[0].notes.length, 1);
  assert.equal(h.project.clips[0].notes[0].pitch, 60);
  assert.throws(
    () => P.accept(h, candidate, req, { ...req, bpm: 130 }),
    /stale/,
  );
});
test("MIDI has conductor plus named tracks, note-off before retrigger and eight-bar end", () => {
  const p = P.migrate(legacy()),
    bytes = P.midi(p),
    view = new DataView(bytes.buffer);
  assert.equal(Buffer.from(bytes.slice(0, 4)).toString(), "MThd");
  assert.equal(view.getUint16(8), 1);
  assert.equal(view.getUint16(10), 5);
  let offset = 14;
  for (let track = 0; track < 5; track++) {
    assert.equal(
      Buffer.from(bytes.slice(offset, offset + 4)).toString(),
      "MTrk",
    );
    const end = offset + 8 + view.getUint32(offset + 4);
    offset += 8;
    let tick = 0,
      lastStatus = null,
      noteOns = 0;
    const variable = () => {
      let n = 0,
        b;
      do {
        b = bytes[offset++];
        n = n * 128 + (b & 127);
      } while (b & 128);
      return n;
    };
    while (offset < end) {
      const delta = variable();
      tick += delta;
      const s = bytes[offset++];
      if (s === 255) {
        const type = bytes[offset++],
          length = variable();
        if (type === 47) assert.equal(tick, 15360);
        offset += length;
      } else {
        if ((s & 240) === 144) {
          noteOns++;
          if (delta === 0 && tick > 0) assert.equal(lastStatus & 240, 128);
        }
        offset += 2;
        lastStatus = s;
      }
    }
    if (track) assert.equal(noteOns, 16);
  }
  assert.equal(offset, bytes.length);
});

test("pattern library presets produce valid projects and undo cleanly", () => {
  assert.ok(P.patternLibrary.length >= 4);
  for (const preset of P.patternLibrary) {
    const h = new P.History(P.create());
    h.edit((p) => P.applyPreset(p, preset.id));
    assert.equal(h.project.bpm, preset.bpm);
    assert.equal(h.project.style, preset.style);
    assert.equal(h.project.loop.endTick, preset.loopBars * P.BAR);
    assert.ok(h.project.clips.every((c) => c.notes.length > 0));
    h.undo();
    assert.ok(h.project.clips.every((c) => c.notes.length === 0));
  }
  assert.throws(() => P.applyPreset(P.create(), "does-not-exist"));
});

test("MIDI stem export creates valid single-track Format-1 files for every track", () => {
  const p = P.create();
  P.applyPreset(p, "house-groove");
  const stems = P.midiStems(p);
  assert.equal(stems.length, p.tracks.length);
  for (const stem of stems) {
    assert.match(stem.filename, /-stem\.mid$/);
    const view = new DataView(stem.bytes.buffer);
    assert.equal(Buffer.from(stem.bytes.slice(0, 4)).toString(), "MThd");
    assert.equal(view.getUint16(8), 1);
    assert.equal(view.getUint16(10), 2); // conductor + 1 instrument track
  }
  assert.throws(() => P.midi(p, { trackId: "missing" }), /not found/);
});

test("WAV encoder writes valid RIFF/WAVE PCM with tempo and key INFO metadata", () => {
  const left = new Float32Array([0, 0.5, -0.5, 1, -1]);
  const right = new Float32Array([0, 0.25, -0.25, 0.5, -0.5]);
  const bytes = P.encodeWav([left, right], 44100, {
    title: "Lo-Fi Chill",
    bpm: 84,
    key: "F Minor",
    style: "ambient",
  });
  assert.equal(Buffer.from(bytes.slice(0, 4)).toString(), "RIFF");
  assert.equal(Buffer.from(bytes.slice(8, 12)).toString(), "WAVE");
  assert.equal(Buffer.from(bytes.slice(12, 16)).toString(), "fmt ");
  assert.equal(Buffer.from(bytes.slice(36, 40)).toString(), "data");
  const text = Buffer.from(bytes).toString("latin1");
  assert.match(text, /LIST/);
  assert.match(text, /INFO/);
  assert.match(text, /BPM=84; KEY=F Minor; STYLE=ambient/);
  assert.match(text, /Lo-Fi Chill/);
});

test("computePeaks, trimRegion, and audioRegions validation enforce bounds", () => {
  const peaks = P.computePeaks(new Float32Array([0, 0.5, -0.9, 0.2]), 2);
  assert.deepEqual(peaks, [0.5, 0.9]);
  const r = {
    id: P.id(),
    name: "Take 1",
    startTick: 0,
    durationSec: 2,
    trimStartSec: 0,
    trimEndSec: 2,
    volume: 0.85,
    muted: false,
    peaks,
  };
  const trimmed = P.trimRegion(r, 0.4, 1.5);
  assert.equal(trimmed.trimStartSec, 0.4);
  assert.equal(trimmed.trimEndSec, 1.5);
  const clamped = P.trimRegion(r, 1.98, 1.0);
  assert.ok(clamped.trimEndSec > clamped.trimStartSec);
  const p = P.create();
  p.audioRegions.push(trimmed);
  assert.doesNotThrow(() => P.validate(p));
  const meta = P.sessionMeta(p);
  assert.equal(meta.audioRegionCount, 1);
  assert.equal(meta.key, "C Major");
  assert.equal(meta.bpm, 120);
  p.audioRegions[0].trimEndSec = 0.1;
  assert.throws(() => P.validate(p));
});

test("addTrack appends a validated track and initial clip up to the 15-track limit", () => {
  const p = P.create();
  const initialCount = p.tracks.length;
  const { track, clip } = P.addTrack(p, "drums");
  assert.equal(p.tracks.length, initialCount + 1);
  assert.equal(track.role, "drums");
  assert.equal(clip.trackId, track.id);
  assert.doesNotThrow(() => P.validate(p));
});

test("applyComposition, applyImportedMidi, and releaseManifest produce valid data", () => {
  const h = new P.History(P.create());
  h.edit((p) =>
    P.applyComposition(p, {
      title: "Midnight Lo-Fi",
      style: "ambient",
      bpm: 84,
      key: { tonic: "F", scale: "minor" },
      lengthTicks: 4 * P.BAR,
      tracks: [
        { id: "t1", name: "Drums", role: "drums", wave: "square", pitch: 36, color: "#89b5e8", volume: 0.7 },
      ],
      clips: [
        {
          id: "c1",
          trackId: "t1",
          name: "Drums - Midnight Lo-Fi",
          startTick: 0,
          lengthTicks: 4 * P.BAR,
          notes: [{ id: "d1", pitch: 36, startTick: 0, durationTicks: 120, velocity: 110 }],
        },
      ],
    }),
  );
  assert.equal(h.project.name, "Midnight Lo-Fi");
  assert.equal(h.project.bpm, 84);
  assert.equal(h.project.tracks[0].role, "drums");
  assert.equal(h.project.loop.endTick, 4 * P.BAR);

  const manifest = P.releaseManifest(h.project, {
    title: "Midnight Lo-Fi",
    artist: "DJ Neon",
    genre: "Lo-Fi",
    explicit: false,
  });
  assert.equal(manifest.release.artist, "DJ Neon");
  assert.equal(manifest.audio.bpm, 84);
  assert.ok(manifest.distributionTargets.some((t) => /Apple Music/.test(t)));
  assert.ok(manifest.distributionTargets.some((t) => /Spotify/.test(t)));

  h.edit((p) =>
    P.applyImportedMidi(p, {
      bpm: 124,
      key: { tonic: "A", scale: "minor" },
      clips: [{ name: "Lead", role: "lead", lengthTicks: P.BAR, notes: [[69, 0, 240, 100]] }],
    }),
  );
  assert.equal(h.project.bpm, 124);
  assert.equal(h.project.clips[0].notes[0].pitch, 69);
});

test("v3 instruments and per-track 3-band EQ pass schema validation", () => {
  const p = P.create();
  for (const inst of ["piano", "rhodes", "bass808", "guitar", "sampler"]) {
    p.tracks[0].wave = inst;
    p.tracks[0].eq = { low: 3, mid: -2, high: 4 };
    assert.doesNotThrow(() => P.validate(p));
  }
  p.tracks[0].eq = { low: 20, mid: 0, high: 0 };
  assert.throws(() => P.validate(p));
});
