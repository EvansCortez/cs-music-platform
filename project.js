(function (root) {
  "use strict";
  const PPQ = 480,
    BAR = 1920;
  const copy = (value) => JSON.parse(JSON.stringify(value));
  const id = () =>
    `id-${globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`}`;
  const roles = ["drums", "bass", "chords", "lead", "pad", "other"];
  const styles = ["balanced", "melodic", "beat", "ambient"];
  const instruments = [
    "sine",
    "triangle",
    "sawtooth",
    "square",
    "piano",
    "rhodes",
    "bass808",
    "guitar",
    "sampler",
  ];
  const presets = [
    {
      name: "Lead",
      role: "lead",
      wave: "sine",
      pitch: 72,
      color: "#54cbb1",
      volume: 0.72,
    },
    {
      name: "Harmony",
      role: "pad",
      wave: "triangle",
      pitch: 69,
      color: "#e1ad54",
      volume: 0.58,
    },
    {
      name: "Bass",
      role: "bass",
      wave: "sawtooth",
      pitch: 55,
      color: "#e78292",
      volume: 0.64,
    },
    {
      name: "Pulse",
      role: "other",
      wave: "square",
      pitch: 64,
      color: "#89b5e8",
      volume: 0.38,
    },
  ];
  function addTrack(p, role = "lead") {
    const colors = [
      "#54cbb1",
      "#e1ad54",
      "#e78292",
      "#89b5e8",
      "#b794f4",
      "#f6ad55",
      "#68d391",
      "#f687b3",
    ];
    const roleDefaults = {
      lead: { wave: "sine", pitch: 72, volume: 0.72 },
      pad: { wave: "triangle", pitch: 69, volume: 0.58 },
      chords: { wave: "triangle", pitch: 64, volume: 0.6 },
      bass: { wave: "sawtooth", pitch: 48, volume: 0.66 },
      drums: { wave: "square", pitch: 36, volume: 0.7 },
      other: { wave: "square", pitch: 64, volume: 0.48 },
    };
    const spec = roleDefaults[role] || roleDefaults.other;
    const label = role.charAt(0).toUpperCase() + role.slice(1);
    const sameCount = p.tracks.filter((t) => t.role === role).length;
    const track = {
      id: id(),
      name: sameCount ? `${label} ${sameCount + 1}` : label,
      role: roles.includes(role) ? role : "other",
      wave: spec.wave,
      pitch: spec.pitch,
      color: colors[p.tracks.length % colors.length],
      volume: spec.volume,
      muted: false,
      solo: false,
      pan: 0,
    };
    p.tracks.push(track);
    const clipObj = {
      id: id(),
      trackId: track.id,
      name: track.name,
      startTick: 0,
      lengthTicks: BAR,
      notes: [],
    };
    p.clips.push(clipObj);
    validate(p);
    return { track, clip: clipObj };
  }
  function create() {
    const now = new Date().toISOString();
    const tracks = presets.map((p) => ({
      ...p,
      id: id(),
      muted: false,
      solo: false,
      pan: 0,
    }));
    return {
      version: 2,
      id: id(),
      name: "Untitled Session",
      createdAt: now,
      updatedAt: now,
      ppq: PPQ,
      bpm: 120,
      timeSignature: [4, 4],
      key: { tonic: "C", scale: "major" },
      style: "balanced",
      lengthTicks: 8 * BAR,
      loop: { startTick: 0, endTick: 8 * BAR },
      tracks,
      clips: tracks.map((t) => ({
        id: id(),
        trackId: t.id,
        name: t.name,
        startTick: 0,
        lengthTicks: BAR,
        notes: [],
      })),
      audioRegions: [],
    };
  }
  const integer = (v, min, max) => Number.isInteger(v) && v >= min && v <= max;
  function validate(p) {
    const fail = () => {
      throw new Error("Invalid project data.");
    };
    if (
      !p ||
      p.version !== 2 ||
      typeof p.id !== "string" ||
      typeof p.name !== "string" ||
      p.name.length > 64 ||
      p.ppq !== PPQ ||
      !Number.isInteger(p.bpm) ||
      p.bpm < 70 ||
      p.bpm > 180 ||
      JSON.stringify(p.timeSignature) !== "[4,4]" ||
      !styles.includes(p.style) ||
      ![
        "C",
        "C#",
        "D",
        "D#",
        "E",
        "F",
        "F#",
        "G",
        "G#",
        "A",
        "A#",
        "B",
      ].includes(p.key?.tonic) ||
      !["major", "minor"].includes(p.key?.scale) ||
      p.lengthTicks !== 8 * BAR ||
      !integer(p.loop?.startTick, 0, p.lengthTicks - 1) ||
      !integer(p.loop?.endTick, p.loop.startTick + 1, p.lengthTicks) ||
      !Array.isArray(p.tracks) ||
      !p.tracks.length ||
      p.tracks.length > 15 ||
      !Array.isArray(p.clips) ||
      p.clips.length > 256
    )
      fail();
    const ids = new Set();
    const unique = (value) => {
      if (
        typeof value !== "string" ||
        !value.length ||
        value.length > 64 ||
        ids.has(value)
      )
        fail();
      ids.add(value);
    };
    p.tracks.forEach((t) => {
      unique(t.id);
      if (
        typeof t.name !== "string" ||
        !t.name.length ||
        t.name.length > 64 ||
        !roles.includes(t.role) ||
        !instruments.includes(t.wave) ||
        !integer(t.pitch, 0, 127) ||
        typeof t.color !== "string" ||
        !/^#[0-9a-f]{6}$/i.test(t.color) ||
        !Number.isFinite(t.volume) ||
        t.volume < 0 ||
        t.volume > 1 ||
        !Number.isFinite(t.pan) ||
        Math.abs(t.pan) > 1 ||
        typeof t.muted !== "boolean" ||
        typeof t.solo !== "boolean" ||
        (t.eq !== undefined &&
          (!t.eq ||
            !Number.isFinite(t.eq.low) ||
            Math.abs(t.eq.low) > 12 ||
            !Number.isFinite(t.eq.mid) ||
            Math.abs(t.eq.mid) > 12 ||
            !Number.isFinite(t.eq.high) ||
            Math.abs(t.eq.high) > 12))
      )
        fail();
    });
    p.clips.forEach((c) => {
      unique(c.id);
      if (
        !p.tracks.some((t) => t.id === c.trackId) ||
        typeof c.name !== "string" ||
        !integer(c.startTick, 0, p.lengthTicks - 1) ||
        !integer(c.lengthTicks, 1, p.lengthTicks - c.startTick) ||
        !Array.isArray(c.notes) ||
        c.notes.length > 2048
      )
        fail();
      const noteIds = new Set();
      c.notes.forEach((n) => {
        if (
          typeof n.id !== "string" ||
          !n.id.length ||
          n.id.length > 64 ||
          n.id.startsWith("gen-") ||
          noteIds.has(n.id) ||
          !integer(n.pitch, 0, 127) ||
          !integer(n.startTick, 0, c.lengthTicks - 1) ||
          !integer(n.durationTicks, 1, c.lengthTicks - n.startTick) ||
          !integer(n.velocity, 1, 127)
        )
          fail();
        noteIds.add(n.id);
      });
      const sorted = [...c.notes].sort(
        (a, b) => a.pitch - b.pitch || a.startTick - b.startTick,
      );
      for (let i = 1; i < sorted.length; i++) {
        if (
          sorted[i].pitch === sorted[i - 1].pitch &&
          sorted[i].startTick <
            sorted[i - 1].startTick + sorted[i - 1].durationTicks
        )
          fail();
      }
      if (
        p.clips.some(
          (other) =>
            other !== c &&
            other.trackId === c.trackId &&
            other.startTick < c.startTick + c.lengthTicks &&
            c.startTick < other.startTick + other.lengthTicks,
        )
      )
        fail();
    });
    if (p.audioRegions !== undefined) {
      if (!Array.isArray(p.audioRegions) || p.audioRegions.length > 32) fail();
      p.audioRegions.forEach((r) => {
        unique(r.id);
        if (
          typeof r.name !== "string" ||
          !r.name.length ||
          r.name.length > 64 ||
          !integer(r.startTick, 0, p.lengthTicks - 1) ||
          !Number.isFinite(r.durationSec) ||
          r.durationSec <= 0 ||
          !Number.isFinite(r.trimStartSec) ||
          r.trimStartSec < 0 ||
          !Number.isFinite(r.trimEndSec) ||
          r.trimEndSec <= r.trimStartSec ||
          r.trimEndSec > r.durationSec + 1e-6 ||
          !Number.isFinite(r.volume) ||
          r.volume < 0 ||
          r.volume > 1 ||
          typeof r.muted !== "boolean" ||
          !Array.isArray(r.peaks) ||
          r.peaks.length > 512 ||
          r.peaks.some((v) => !Number.isFinite(v) || v < 0 || v > 1)
        )
          fail();
      });
    }
    return p;
  }
  function migrate(old) {
    if (old?.version === 2) return validate(copy(old));
    if (
      !old ||
      old.version !== 1 ||
      !Array.isArray(old.grid) ||
      old.grid.length !== 4 ||
      old.grid.some(
        (r) =>
          !Array.isArray(r) ||
          r.length !== 16 ||
          r.some((v) => v !== 0 && v !== 1),
      ) ||
      !Array.isArray(old.tracks) ||
      old.tracks.length !== 4
    )
      throw new Error("Invalid legacy session.");
    const p = create();
    p.bpm = old.bpm;
    p.style = old.style;
    p.loop.endTick = BAR;
    p.tracks.forEach((t, i) => {
      const saved = old.tracks[i];
      t.name = saved.name;
      t.muted = saved.muted;
      t.volume = saved.volume;
      p.clips[i].name = saved.name;
      p.clips[i].notes = old.grid[i].flatMap((v, s) =>
        v
          ? [
              {
                id: id(),
                pitch: t.pitch,
                startTick: s * 120,
                durationTicks: 120,
                velocity: 100,
              },
            ]
          : [],
      );
    });
    return validate(p);
  }
  class History {
    constructor(project) {
      this.project = validate(copy(project));
      this.past = [];
      this.future = [];
    }
    edit(mutator) {
      const next = copy(this.project);
      mutator(next);
      validate(next);
      if (JSON.stringify(next) === JSON.stringify(this.project)) return;
      this.past.push(copy(this.project));
      if (this.past.length > 100) this.past.shift();
      this.future = [];
      next.updatedAt = new Date().toISOString();
      this.project = next;
    }
    undo() {
      if (this.past.length) {
        this.future.push(this.project);
        this.project = this.past.pop();
      }
    }
    redo() {
      if (this.future.length) {
        this.past.push(this.project);
        this.project = this.future.pop();
      }
    }
  }
  function request(p, clipId, options) {
    const c = p.clips.find((v) => v.id === clipId),
      t = p.tracks.find((v) => v.id === c?.trackId);
    if (!c || !t) throw new Error("Select a clip first.");
    return {
      mode: "variation",
      style: p.style,
      bpm: p.bpm,
      timeSignature: [4, 4],
      ppq: PPQ,
      key: copy(p.key),
      tracks: [{ id: t.id, name: t.name, role: t.role }],
      clips: [
        {
          id: c.id,
          trackId: t.id,
          startTick: c.startTick,
          lengthTicks: c.lengthTicks,
          notes: copy(c.notes).sort(
            (a, b) =>
              a.startTick - b.startTick ||
              a.pitch - b.pitch ||
              a.id.localeCompare(b.id),
          ),
        },
      ],
      targetClipIds: [c.id],
      options: copy(options),
    };
  }
  function accept(history, candidate, originalRequest, currentRequest) {
    if (JSON.stringify(originalRequest) !== JSON.stringify(currentRequest))
      throw new Error("This preview is stale. Generate again.");
    if (
      candidate?.sourceClipId !== originalRequest.targetClipIds[0] ||
      candidate.clip?.trackId !== originalRequest.clips[0].trackId ||
      candidate.clip?.startTick !== originalRequest.clips[0].startTick ||
      candidate.clip?.lengthTicks !== originalRequest.clips[0].lengthTicks
    )
      throw new Error("Invalid candidate.");
    for (const lock of originalRequest.options?.locks || []) {
      const source = originalRequest.clips
        .find((c) => c.id === lock.clipId)
        ?.notes.find((n) => n.id === lock.noteId);
      const proposed = candidate.clip.notes?.find((n) => n.id === lock.noteId);
      if (
        !source ||
        !proposed ||
        proposed.origin !== "source" ||
        ["id", "pitch", "startTick", "durationTicks", "velocity"].some(
          (key) => source[key] !== proposed[key],
        )
      ) {
        throw new Error("AI changed a protected note. Original kept.");
      }
    }
    history.edit((p) => {
      const c = p.clips.find((v) => v.id === candidate.sourceClipId);
      c.notes = candidate.clip.notes.map((n) => ({
        id: n.origin === "generated" ? id() : n.id,
        pitch: n.pitch,
        startTick: n.startTick,
        durationTicks: n.durationTicks,
        velocity: n.velocity,
      }));
    });
  }
  const patternLibrary = [
    {
      id: "lofi-chill",
      name: "Lo-Fi Chill",
      bpm: 84,
      style: "ambient",
      key: { tonic: "F", scale: "minor" },
      loopBars: 2,
      tracks: [
        {
          // Lead (F minor pentatonic melody)
          notes: [
            [72, 0, 240, 88],
            [75, 480, 240, 82],
            [77, 840, 360, 92],
            [75, 1440, 240, 78],
            [72, 1920, 360, 86],
            [70, 2400, 240, 80],
            [68, 2880, 480, 84],
            [72, 3480, 360, 76],
          ],
        },
        {
          // Harmony (Fm7 -> DbMaj7 chords)
          notes: [
            [60, 0, 1680, 68],
            [63, 0, 1680, 66],
            [65, 0, 1680, 70],
            [68, 0, 1680, 64],
            [61, 1920, 1680, 68],
            [65, 1920, 1680, 66],
            [68, 1920, 1680, 70],
            [72, 1920, 1680, 64],
          ],
        },
        {
          // Bass
          notes: [
            [41, 0, 720, 96],
            [41, 1080, 360, 84],
            [44, 1560, 240, 80],
            [49, 1920, 720, 94],
            [49, 2880, 360, 84],
            [48, 3360, 360, 82],
          ],
        },
        {
          // Pulse
          notes: [
            [65, 240, 120, 52],
            [65, 720, 120, 60],
            [65, 1200, 120, 50],
            [65, 1680, 120, 58],
            [65, 2160, 120, 52],
            [65, 2640, 120, 62],
            [65, 3120, 120, 50],
            [65, 3600, 120, 58],
          ],
        },
      ],
    },
    {
      id: "house-groove",
      name: "House Groove",
      bpm: 124,
      style: "beat",
      key: { tonic: "A", scale: "minor" },
      loopBars: 1,
      tracks: [
        {
          // Lead stab
          notes: [
            [69, 360, 120, 96],
            [72, 720, 120, 88],
            [76, 1200, 240, 102],
            [74, 1680, 120, 90],
          ],
        },
        {
          // Harmony offbeat chords (Am7)
          notes: [
            [60, 240, 240, 78],
            [64, 240, 240, 78],
            [67, 240, 240, 78],
            [60, 720, 240, 74],
            [64, 720, 240, 74],
            [67, 720, 240, 74],
            [60, 1200, 240, 80],
            [64, 1200, 240, 80],
            [67, 1200, 240, 80],
            [60, 1680, 240, 76],
            [64, 1680, 240, 76],
            [67, 1680, 240, 76],
          ],
        },
        {
          // Bass syncopated
          notes: [
            [45, 0, 240, 110],
            [45, 360, 120, 96],
            [48, 720, 240, 104],
            [50, 1080, 120, 96],
            [52, 1440, 240, 108],
            [48, 1800, 120, 92],
          ],
        },
        {
          // Four-on-the-floor pulse
          notes: [
            [57, 0, 120, 112],
            [57, 480, 120, 108],
            [57, 960, 120, 112],
            [57, 1440, 120, 108],
          ],
        },
      ],
    },
    {
      id: "synthwave-drive",
      name: "Synthwave Drive",
      bpm: 108,
      style: "melodic",
      key: { tonic: "D", scale: "minor" },
      loopBars: 2,
      tracks: [
        {
          // Lead arp/melody
          notes: [
            [74, 0, 240, 98],
            [77, 240, 240, 92],
            [81, 480, 480, 104],
            [79, 960, 240, 94],
            [77, 1200, 240, 90],
            [76, 1440, 480, 96],
            [74, 1920, 480, 100],
            [72, 2400, 240, 92],
            [74, 2640, 240, 94],
            [77, 2880, 480, 102],
            [76, 3360, 480, 92],
          ],
        },
        {
          // Harmony pad (Dm -> Bb)
          notes: [
            [62, 0, 1920, 72],
            [65, 0, 1920, 70],
            [69, 0, 1920, 72],
            [58, 1920, 1920, 72],
            [62, 1920, 1920, 70],
            [65, 1920, 1920, 72],
          ],
        },
        {
          // Driving 8th-note bass
          notes: [
            [38, 0, 240, 106],
            [38, 240, 240, 94],
            [38, 480, 240, 102],
            [38, 720, 240, 94],
            [38, 960, 240, 106],
            [38, 1200, 240, 94],
            [38, 1440, 240, 102],
            [38, 1680, 240, 94],
            [46, 1920, 240, 106],
            [46, 2160, 240, 94],
            [46, 2400, 240, 102],
            [46, 2640, 240, 94],
            [48, 2880, 240, 106],
            [48, 3120, 240, 94],
            [48, 3360, 240, 102],
            [48, 3600, 240, 94],
          ],
        },
        {
          // Snare-like backbeat pulse
          notes: [
            [62, 480, 120, 92],
            [62, 1440, 120, 96],
            [62, 2400, 120, 92],
            [62, 3360, 120, 96],
          ],
        },
      ],
    },
    {
      id: "neo-soul-pocket",
      name: "Neo-Soul Pocket",
      bpm: 92,
      style: "balanced",
      key: { tonic: "C", scale: "major" },
      loopBars: 1,
      tracks: [
        {
          // Lead motif
          notes: [
            [76, 120, 240, 90],
            [74, 480, 120, 84],
            [72, 720, 360, 94],
            [71, 1320, 240, 82],
            [74, 1680, 240, 88],
          ],
        },
        {
          // Cmaj9 -> Am9
          notes: [
            [60, 0, 840, 74],
            [64, 0, 840, 72],
            [67, 0, 840, 72],
            [71, 0, 840, 70],
            [57, 960, 840, 74],
            [60, 960, 840, 72],
            [64, 960, 840, 72],
            [67, 960, 840, 70],
          ],
        },
        {
          // Warm bass
          notes: [
            [48, 0, 480, 98],
            [48, 600, 240, 86],
            [45, 960, 480, 96],
            [43, 1560, 240, 88],
          ],
        },
        {
          // Pocket pulse
          notes: [
            [64, 0, 120, 68],
            [64, 360, 120, 56],
            [64, 720, 120, 66],
            [64, 1200, 120, 60],
            [64, 1560, 120, 64],
          ],
        },
      ],
    },
  ];
  function applyPreset(p, presetId) {
    const preset = patternLibrary.find((item) => item.id === presetId);
    if (!preset) throw new Error("Unknown pattern preset.");
    const lengthTicks = preset.loopBars * BAR;
    p.name = preset.name;
    p.bpm = preset.bpm;
    p.style = preset.style;
    p.key = copy(preset.key);
    p.loop = { startTick: 0, endTick: lengthTicks };
    p.clips = p.tracks.map((t, index) => {
      const pattern = preset.tracks[index]?.notes || [];
      return {
        id: id(),
        trackId: t.id,
        name: `${t.name} - ${preset.name}`,
        startTick: 0,
        lengthTicks,
        notes: pattern.map(([pitch, startTick, durationTicks, velocity]) => ({
          id: id(),
          pitch,
          startTick,
          durationTicks,
          velocity,
        })),
      };
    });
    return validate(p);
  }
  function midi(p, options = {}) {
    validate(p);
    const selectedTracks = options.trackId
      ? p.tracks
          .map((t, index) => ({ track: t, index }))
          .filter(({ track }) => track.id === options.trackId)
      : p.tracks.map((t, index) => ({ track: t, index }));
    if (options.trackId && !selectedTracks.length)
      throw new Error("Track not found.");
    const u16 = (n) => [(n >> 8) & 255, n & 255];
    const u32 = (n) => [n >>> 24, (n >>> 16) & 255, (n >>> 8) & 255, n & 255];
    const text = (s) => Array.from(new TextEncoder().encode(s));
    const vlq = (n) => {
      const b = [n & 127];
      while ((n = Math.floor(n / 128))) b.unshift((n & 127) | 128);
      return b;
    };
    function chunk(events) {
      events.sort((a, b) => a.tick - b.tick || a.order - b.order);
      let last = 0;
      const bytes = [];
      for (const e of events) {
        bytes.push(...vlq(e.tick - last), ...e.bytes);
        last = e.tick;
      }
      bytes.push(...vlq(p.lengthTicks - last), 255, 47, 0);
      return [...text("MTrk"), ...u32(bytes.length), ...bytes];
    }
    const tempo = Math.round(60000000 / p.bpm);
    const keySfMap = {
      major: { C: 0, G: 1, D: 2, A: 3, E: 4, B: 5, "F#": 6, "C#": 7, F: -1, "A#": -2, "D#": -3, "G#": -4 },
      minor: { A: 0, E: 1, B: 2, "F#": 3, "C#": 4, "G#": 5, "D#": 6, "A#": 7, D: -1, G: -2, C: -3, F: -4 },
    };
    const sf = (keySfMap[p.key.scale]?.[p.key.tonic] ?? 0) & 255;
    const mi = p.key.scale === "minor" ? 1 : 0;
    const chunks = [
      chunk([
        {
          tick: 0,
          order: 0,
          bytes: [
            255,
            81,
            3,
            (tempo >> 16) & 255,
            (tempo >> 8) & 255,
            tempo & 255,
          ],
        },
        { tick: 0, order: 0, bytes: [255, 88, 4, 4, 2, 24, 8] },
        { tick: 0, order: 0, bytes: [255, 89, 2, sf, mi] },
      ]),
    ];
    selectedTracks.forEach(({ track: t, index: i }) => {
      const channel = i >= 9 ? i + 1 : i;
      const name = text(t.name);
      const events = [
        { tick: 0, order: 0, bytes: [255, 3, ...vlq(name.length), ...name] },
        {
          tick: 0,
          order: 0,
          bytes: [176 | channel, 7, Math.round(t.volume * 127)],
        },
        {
          tick: 0,
          order: 0,
          bytes: [176 | channel, 10, Math.round((t.pan + 1) * 63.5)],
        },
      ];
      p.clips
        .filter((c) => c.trackId === t.id)
        .forEach((c) =>
          c.notes.forEach((n) => {
            events.push(
              {
                tick: c.startTick + n.startTick,
                order: 2,
                bytes: [144 | channel, n.pitch, n.velocity],
              },
              {
                tick: c.startTick + n.startTick + n.durationTicks,
                order: 1,
                bytes: [128 | channel, n.pitch, 0],
              },
            );
          }),
        );
      chunks.push(chunk(events));
    });
    return new Uint8Array([
      ...text("MThd"),
      0,
      0,
      0,
      6,
      0,
      1,
      ...u16(chunks.length),
      ...u16(PPQ),
      ...chunks.flat(),
    ]);
  }
  function midiStems(p) {
    validate(p);
    return p.tracks.map((t, index) => {
      const slug =
        t.name
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "-")
          .replace(/^-|-$/g, "") || `track-${index + 1}`;
      return {
        trackId: t.id,
        name: t.name,
        filename: `${slug}-stem.mid`,
        bytes: midi(p, { trackId: t.id }),
      };
    });
  }
  function noteGesture(note, length, deltaTicks, deltaPitch, resize = false) {
    const snap = (tick) => Math.round(tick / 120) * 120;
    if (resize) {
      return {
        ...note,
        durationTicks: Math.max(
          1,
          Math.min(
            length - note.startTick,
            Math.max(120, snap(note.durationTicks + deltaTicks)),
          ),
        ),
      };
    }
    return {
      ...note,
      startTick: Math.max(
        0,
        Math.min(
          length - note.durationTicks,
          snap(note.startTick + deltaTicks),
        ),
      ),
      pitch: Math.max(0, Math.min(127, note.pitch + Math.round(deltaPitch))),
    };
  }
  function clipGesture(clip, projectLength, deltaTicks, resize = false) {
    const snap = (tick) => Math.round(tick / BAR) * BAR;
    if (resize) {
      const lastNoteEnd = Math.max(
        1,
        ...clip.notes.map((n) => n.startTick + n.durationTicks),
      );
      const minimum = Math.ceil(lastNoteEnd / BAR) * BAR;
      return {
        ...clip,
        lengthTicks: Math.min(
          projectLength - clip.startTick,
          Math.max(minimum, snap(clip.lengthTicks + deltaTicks)),
        ),
      };
    }
    return {
      ...clip,
      startTick: Math.max(
        0,
        Math.min(
          projectLength - clip.lengthTicks,
          snap(clip.startTick + deltaTicks),
        ),
      ),
    };
  }
  function moveNotes(notes, length, deltaTicks, deltaPitch) {
    if (!notes.length) return [];
    const first = Math.min(...notes.map((n) => n.startTick));
    const last = Math.max(...notes.map((n) => n.startTick + n.durationTicks));
    const low = Math.min(...notes.map((n) => n.pitch));
    const high = Math.max(...notes.map((n) => n.pitch));
    const time = Math.max(
      -first,
      Math.min(length - last, Math.round(deltaTicks / 120) * 120),
    );
    const pitch = Math.max(-low, Math.min(127 - high, Math.round(deltaPitch)));
    return notes.map((n) => ({
      ...n,
      startTick: n.startTick + time,
      pitch: n.pitch + pitch,
    }));
  }
  function computePeaks(samples, bins = 96) {
    if (!samples || !samples.length || bins <= 0) return [];
    const count = Math.min(bins, samples.length);
    const step = samples.length / count;
    const peaks = [];
    for (let i = 0; i < count; i++) {
      const start = Math.floor(i * step);
      const end = Math.max(start + 1, Math.floor((i + 1) * step));
      let peak = 0;
      for (let j = start; j < end && j < samples.length; j++) {
        const v = Math.abs(samples[j]);
        if (v > peak) peak = v;
      }
      peaks.push(Math.min(1, Number(peak.toFixed(4))));
    }
    return peaks;
  }
  function trimRegion(region, trimStartSec, trimEndSec) {
    const minLen = Math.min(0.05, region.durationSec);
    const start = Math.max(
      0,
      Math.min(region.durationSec - minLen, Number(trimStartSec) || 0),
    );
    const end = Math.max(
      start + minLen,
      Math.min(region.durationSec, Number(trimEndSec) || region.durationSec),
    );
    return {
      ...region,
      trimStartSec: Number(start.toFixed(3)),
      trimEndSec: Number(end.toFixed(3)),
    };
  }
  function sessionMeta(p) {
    const durationSec = (p.lengthTicks / PPQ) * (60 / p.bpm);
    const scale = p.key.scale === "minor" ? "Minor" : "Major";
    return {
      name: p.name,
      bpm: p.bpm,
      key: `${p.key.tonic} ${scale}`,
      timeSignature: `${p.timeSignature[0]}/${p.timeSignature[1]}`,
      style: p.style,
      durationSec: Number(durationSec.toFixed(2)),
      trackCount: p.tracks.length,
      clipCount: p.clips.length,
      audioRegionCount: (p.audioRegions || []).length,
    };
  }
  function encodeWav(channels, sampleRate = 44100, meta = {}) {
    const numChannels = channels.length;
    if (!numChannels) throw new Error("No audio channels to encode.");
    const length = channels[0].length;
    const bytesPerSample = 2;
    const dataSize = length * numChannels * bytesPerSample;
    const enc = new TextEncoder();
    const infoFields = [
      ["INAM", meta.title || "Untitled Session"],
      [
        "ICMT",
        `BPM=${meta.bpm || 120}; KEY=${meta.key || "C Major"}; STYLE=${meta.style || "balanced"}`,
      ],
      ["ISFT", "CS Music Platform"],
    ];
    const infoParts = [];
    for (const [tag, value] of infoFields) {
      const strBytes = enc.encode(`${value}\0`);
      const pad = strBytes.length % 2;
      const chunk = new Uint8Array(8 + strBytes.length + pad);
      chunk.set(enc.encode(tag), 0);
      new DataView(chunk.buffer).setUint32(4, strBytes.length, true);
      chunk.set(strBytes, 8);
      infoParts.push(chunk);
    }
    const infoPayloadSize =
      4 + infoParts.reduce((sum, part) => sum + part.length, 0);
    const listChunkSize = 8 + infoPayloadSize;
    const totalSize = 44 + dataSize + listChunkSize;
    const buffer = new ArrayBuffer(totalSize);
    const view = new DataView(buffer);
    const out = new Uint8Array(buffer);
    const writeStr = (offset, str) => {
      out.set(enc.encode(str), offset);
    };
    writeStr(0, "RIFF");
    view.setUint32(4, totalSize - 8, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true); // PCM
    view.setUint16(22, numChannels, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * numChannels * bytesPerSample, true);
    view.setUint16(32, numChannels * bytesPerSample, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, dataSize, true);
    let offset = 44;
    for (let i = 0; i < length; i++) {
      for (let c = 0; c < numChannels; c++) {
        const sample = Math.max(-1, Math.min(1, channels[c][i] || 0));
        view.setInt16(
          offset,
          sample < 0 ? Math.round(sample * 0x8000) : Math.round(sample * 0x7fff),
          true,
        );
        offset += 2;
      }
    }
    writeStr(offset, "LIST");
    view.setUint32(offset + 4, infoPayloadSize, true);
    writeStr(offset + 8, "INFO");
    offset += 12;
    for (const part of infoParts) {
      out.set(part, offset);
      offset += part.length;
    }
    return out;
  }
  function applyComposition(p, comp) {
    if (!comp || !Array.isArray(comp.tracks) || !Array.isArray(comp.clips))
      throw new Error("Invalid AI composition.");
    const trackIdMap = new Map();
    p.name = String(comp.title || "AI Composition").slice(0, 64);
    p.bpm = Math.max(70, Math.min(180, Math.round(comp.bpm || 120)));
    p.style = styles.includes(comp.style) ? comp.style : "balanced";
    if (comp.key?.tonic && comp.key?.scale) p.key = copy(comp.key);
    const lengthTicks = Math.max(
      BAR,
      Math.min(p.lengthTicks, Number(comp.lengthTicks) || 4 * BAR),
    );
    p.loop = { startTick: 0, endTick: lengthTicks };
    p.tracks = comp.tracks.slice(0, 15).map((t) => {
      const nextId = id();
      trackIdMap.set(t.id, nextId);
      return {
        id: nextId,
        name: String(t.name || "Track").slice(0, 64),
        role: roles.includes(t.role) ? t.role : "other",
        wave: instruments.includes(t.wave) ? t.wave : "sine",
        pitch: Number.isInteger(t.pitch) ? Math.max(0, Math.min(127, t.pitch)) : 60,
        color: /^#[0-9a-f]{6}$/i.test(t.color || "") ? t.color : "#54cbb1",
        volume: Number.isFinite(t.volume) ? Math.max(0, Math.min(1, t.volume)) : 0.7,
        muted: Boolean(t.muted),
        solo: Boolean(t.solo),
        pan: Number.isFinite(t.pan) ? Math.max(-1, Math.min(1, t.pan)) : 0,
      };
    });
    p.clips = comp.clips
      .filter((c) => trackIdMap.has(c.trackId))
      .map((c) => ({
        id: id(),
        trackId: trackIdMap.get(c.trackId),
        name: String(c.name || "Clip").slice(0, 64),
        startTick: Math.max(0, Math.min(p.lengthTicks - BAR, Number(c.startTick) || 0)),
        lengthTicks: Math.max(BAR, Math.min(p.lengthTicks, Number(c.lengthTicks) || lengthTicks)),
        notes: (c.notes || []).map((n) => ({
          id: id(),
          pitch: Math.max(0, Math.min(127, Math.round(n.pitch))),
          startTick: Math.max(0, Math.round(n.startTick)),
          durationTicks: Math.max(1, Math.round(n.durationTicks)),
          velocity: Math.max(1, Math.min(127, Math.round(n.velocity || 90))),
        })),
      }));
    return validate(p);
  }
  function applyImportedMidi(p, ingested) {
    if (!ingested || !Array.isArray(ingested.clips) || !ingested.clips.length)
      throw new Error("MIDI file contained no playable note tracks.");
    p.bpm = Math.max(70, Math.min(180, Math.round(ingested.bpm || 120)));
    if (ingested.key?.tonic && ingested.key?.scale) p.key = copy(ingested.key);
    p.tracks = [];
    p.clips = [];
    let maxEnd = BAR;
    ingested.clips.slice(0, 15).forEach((c) => {
      const { track, clip } = addTrack(p, c.role || "other");
      track.name = String(c.name || track.name).slice(0, 64);
      clip.name = track.name;
      clip.startTick = 0;
      clip.lengthTicks = Math.max(
        BAR,
        Math.min(p.lengthTicks, Number(c.lengthTicks) || BAR),
      );
      clip.notes = (c.notes || []).map(([pitch, startTick, durationTicks, velocity]) => ({
        id: id(),
        pitch,
        startTick,
        durationTicks,
        velocity,
      }));
      maxEnd = Math.max(maxEnd, clip.lengthTicks);
    });
    p.loop = { startTick: 0, endTick: Math.min(p.lengthTicks, maxEnd) };
    return validate(p);
  }
  function releaseManifest(p, release = {}) {
    const meta = sessionMeta(p);
    return {
      format: "cs-music-platform-release-v1",
      createdAt: new Date().toISOString(),
      release: {
        title: (release.title || p.name || "Untitled Release").slice(0, 128),
        artist: (release.artist || "Independent Artist").slice(0, 128),
        album: (release.album || "Single").slice(0, 128),
        genre: (release.genre || p.style || "Electronic").slice(0, 64),
        explicit: Boolean(release.explicit),
        credits: (release.credits || "Produced in CS Music Platform").slice(0, 256),
        referenceTrack: release.referenceTrack || null,
      },
      audio: {
        format: "WAV (16-bit PCM Stereo)",
        sampleRate: 44100,
        bpm: meta.bpm,
        key: meta.key,
        timeSignature: meta.timeSignature,
        durationSec: meta.durationSec,
      },
      distributionTargets: [
        "Apple Music (Global + KR/JP/CN/IN/LATAM via DistroKid / TuneCore)",
        "Spotify (Global via DistroKid / TuneCore)",
        "Melon / Genie / Bugs (South Korea via Kakao / Dreamus / DistroKid)",
        "QQ Music / NetEase Cloud Music / Kugou (China via TME / TuneCore)",
        "LINE MUSIC / AWA (Japan via TuneCore Japan / DistroKid)",
        "JioSaavn / Gaana (India)",
        "Boomplay (Africa) & Anghami (MENA)",
        "SoundCloud & YouTube Music",
      ],
      tracks: p.tracks.map((t) => ({ name: t.name, role: t.role, wave: t.wave })),
    };
  }
  const api = {
    PPQ,
    BAR,
    copy,
    id,
    presets,
    instruments,
    patternLibrary,
    applyPreset,
    applyComposition,
    applyImportedMidi,
    releaseManifest,
    addTrack,
    create,
    validate,
    migrate,
    History,
    request,
    accept,
    midi,
    midiStems,
    computePeaks,
    trimRegion,
    sessionMeta,
    encodeWav,
    noteGesture,
    clipGesture,
    moveNotes,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.StudioProject = api;
})(globalThis);
