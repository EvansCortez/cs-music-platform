"use strict";
const P = StudioProject,
  $ = (id) => document.getElementById(id);
let history = new P.History(P.create()),
  selectedClip = history.project.clips[0].id,
  selectedNote = null;
let candidate = null,
  sourceRequest = null,
  takes = [],
  activeTakeIndex = 0,
  capabilities = null,
  audition = false,
  generating = false,
  metronomeEnabled = false,
  qwertyEnabled = false,
  masterVolume = 0.5;
let reverbSend = null,
  delaySend = null,
  freqBins = null,
  visualizerMode = "both",
  releaseAudioUrl = null,
  activeReferenceTrack = null;
const fxParams = { reverb: 0.18, delay: 0.12 };
const qwertyMap = {
  a: 60,
  w: 61,
  s: 62,
  e: 63,
  d: 64,
  f: 65,
  t: 66,
  g: 67,
  y: 68,
  h: 69,
  u: 70,
  j: 71,
  k: 72,
};
let audio,
  master,
  analyser,
  samples,
  playing = false,
  starting = false,
  generation = 0;
let timer,
  frame,
  anchor = 0,
  scheduledUntil = 0;
const voices = new Set(),
  api = "http://127.0.0.1:8001";
const v2Key = "cs-music-platform-project-v2",
  v1Key = "cs-music-platform-project-v1";
const aiLocks = new Map();
const selectedNotes = new Set();
const noteElements = new Map();
let midiAccess = null,
  midiOutputId = "";
const audioBuffers = new Map();
const trackSamples = new Map();
let mediaRecorder = null,
  mediaStream = null,
  recordedChunks = [],
  recording = false;
const bridgeUrl = "ws://127.0.0.1:8001/v2/bridge";
let bridgeSocket = null,
  bridgeConnected = false,
  limiterNode = null,
  limiterEnabled = true,
  limiterThreshold = -6;
const voiceParams = {
  cutoff: 4200,
  resonance: 1,
  attack: 0.01,
  release: 0.15,
};
function selectionIds() {
  const valid = new Set(clip()?.notes.map((n) => n.id) || []);
  const ids = new Set([...selectedNotes].filter((id) => valid.has(id)));
  if (!ids.size && valid.has(selectedNote)) ids.add(selectedNote);
  return ids;
}
function selectNote(id, additive = false) {
  if (!additive) selectedNotes.clear();
  if (additive && selectedNotes.has(id)) selectedNotes.delete(id);
  else selectedNotes.add(id);
  selectedNote = selectedNotes.has(id) ? id : [...selectedNotes].at(-1) || null;
}
function isLocked(clipId, noteId) {
  return aiLocks.get(clipId)?.has(noteId) || false;
}
const project = () => history.project,
  clip = () => project().clips.find((c) => c.id === selectedClip);
const status = (message) => {
  $("status").textContent = message;
};
let activeDrag = null;
let dragClickUntil = 0;

// Pointer moves preview a validated copy; only release commits the musical edit.
function bindDrag(element, configure) {
  const click = element.onclick;
  let suppressClick = false;
  element.onclick = (event) => {
    if (suppressClick) {
      suppressClick = false;
      event.preventDefault();
      return;
    }
    click?.(event);
  };
  element.onpointerdown = (down) => {
    if (down.button !== 0 || activeDrag || audition) return;
    const config = configure(down);
    if (!config) return;
    const source = P.copy(project());
    const startX = down.clientX,
      startY = down.clientY;
    let moved = false,
      valid = true,
      proposed = source;
    element.setPointerCapture(down.pointerId);
    const escape = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        finish(true);
      }
    };
    const finish = (cancelled) => {
      document.removeEventListener("keydown", escape);
      element.onpointermove =
        element.onpointerup =
        element.onpointercancel =
        element.onlostpointercapture =
          null;
      if (element.hasPointerCapture(down.pointerId))
        element.releasePointerCapture(down.pointerId);
      activeDrag = null;
      if (!moved) return;
      dragClickUntil = Date.now() + 200;
      suppressClick = true;
      if (cancelled) {
        render();
        status("Drag cancelled.");
        return;
      }
      if (!valid) {
        render();
        status("Move overlaps existing material. Original kept.");
        return;
      }
      if (JSON.stringify(project()) !== JSON.stringify(source)) {
        render();
        status("Session changed during drag. Original kept.");
        return;
      }
      edit((p) => config.apply(p, proposed));
      status("Edit applied.");
    };
    activeDrag = () => finish(true);
    document.addEventListener("keydown", escape);
    element.onpointermove = (event) => {
      if (event.pointerId !== down.pointerId) return;
      const dx = event.clientX - startX,
        dy = event.clientY - startY;
      if (!moved && Math.hypot(dx, dy) < 4) return;
      if (!moved) {
        moved = true;
        stop();
        config.select();
      }
      event.preventDefault();
      proposed = P.copy(source);
      config.update(proposed, dx, dy);
      valid = true;
      try {
        P.validate(proposed);
      } catch {
        valid = false;
      }
      config.preview(proposed);
      element.classList.toggle("drag-invalid", !valid);
      element.classList.add("dragging");
    };
    element.onpointerup = (event) => {
      if (event.pointerId === down.pointerId) finish(false);
    };
    element.onpointercancel = element.onlostpointercapture = () => finish(true);
  };
}
function edit(fn) {
  if (activeDrag) activeDrag();
  try {
    stop();
    audition = false;
    history.edit(fn);
    render();
  } catch (e) {
    status(e.message);
    render();
  }
}
function button(label, action, title = label) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = label;
  b.title = title;
  b.setAttribute("aria-label", title);
  b.onclick = action;
  return b;
}
function input(type, value, label, change, min, max) {
  const el = document.createElement("input");
  el.type = type;
  el.setAttribute("aria-label", label);
  el.title = label;
  if (min !== undefined) el.min = min;
  if (max !== undefined) el.max = max;
  el.value = value;
  el.onchange = () => change(type === "text" ? el.value : Number(el.value));
  return el;
}
function render() {
  const p = project();
  if (!clip()) selectedClip = p.clips[0]?.id;
  for (const [key, value] of [
    ["project-name", p.name],
    ["bpm", p.bpm],
    ["tonic", p.key.tonic],
    ["scale", p.key.scale],
    ["style", p.style],
  ])
    $(key).value = value;
  const meta = P.sessionMeta(p);
  if ($("session-meta"))
    $("session-meta").textContent =
      `${meta.bpm} BPM · ${meta.key} · ${meta.timeSignature} · ${meta.durationSec.toFixed(1)}s`;
  $("undo").disabled = !history.past.length;
  $("redo").disabled = !history.future.length;
  $("loop").value =
    p.loop.endTick - p.loop.startTick === P.BAR
      ? "bar"
      : p.loop.endTick - p.loop.startTick === 2 * P.BAR
        ? "2bars"
        : p.loop.endTick - p.loop.startTick === 4 * P.BAR
          ? "4bars"
          : "song";
  $("arrangement").replaceChildren();
  const ruler = document.createElement("div");
  ruler.className = "arrange-row ruler";
  const label = document.createElement("span");
  label.textContent = "TRACKS";
  ruler.append(label);
  for (let b = 1; b <= 8; b++) {
    const mark = document.createElement("span");
    mark.textContent = b;
    ruler.append(mark);
  }
  $("arrangement").append(ruler);
  p.tracks.forEach((t) => {
    const row = document.createElement("div");
    row.className = "arrange-row";
    const head = document.createElement("div");
    head.className = "track-header";
    head.style.borderLeftColor = t.color;
    const name = input("text", t.name, `${t.name} name`, (v) =>
      edit((p) => {
        p.tracks.find((x) => x.id === t.id).name = v;
      }),
    );
    name.maxLength = 64;
    const headRow = document.createElement("div");
    headRow.className = "track-head-row";
    const removeTrackBtn = button(
      "×",
      () => {
        if (project().tracks.length <= 1) return;
        edit((p) => {
          p.tracks = p.tracks.filter((x) => x.id !== t.id);
          p.clips = p.clips.filter((c) => c.trackId !== t.id);
        });
        status(`Removed track: ${t.name}. Undo restores it.`);
      },
      `Remove ${t.name} track`,
    );
    removeTrackBtn.className = "track-remove";
    removeTrackBtn.disabled = p.tracks.length <= 1;
    headRow.append(name, removeTrackBtn);
    const controls = document.createElement("div");
    controls.className = "track-controls";
    for (const [symbol, key] of [
      ["M", "muted"],
      ["S", "solo"],
    ]) {
      const b = button(
        symbol,
        () =>
          edit((p) => {
            const x = p.tracks.find((x) => x.id === t.id);
            x[key] = !x[key];
          }),
        `${key} ${t.name}`,
      );
      b.setAttribute("aria-pressed", String(t[key]));
      controls.append(b);
    }
    controls.append(
      input(
        "range",
        t.volume * 100,
        `${t.name} volume`,
        (v) =>
          edit((p) => {
            p.tracks.find((x) => x.id === t.id).volume = v / 100;
          }),
        0,
        100,
      ),
      input(
        "range",
        t.pan * 100,
        `${t.name} pan`,
        (v) =>
          edit((p) => {
            p.tracks.find((x) => x.id === t.id).pan = v / 100;
          }),
        -100,
        100,
      ),
    );
    const sounds = document.createElement("div");
    sounds.className = "track-sounds";
    const sound = document.createElement("select");
    sound.setAttribute("aria-label", `${t.name} sound`);
    sound.title = "Synth sound";
    sound.append(
      new Option("Sine - soft", "sine"),
      new Option("Triangle - mellow", "triangle"),
      new Option("Saw - bright", "sawtooth"),
      new Option("Square - hollow", "square"),
      new Option("Acoustic Piano", "piano"),
      new Option("Rhodes EP", "rhodes"),
      new Option("808 Sub Bass", "bass808"),
      new Option("Plucked Guitar", "guitar"),
      new Option("Custom Sampler", "sampler"),
    );
    sound.value = t.wave;
    sound.onchange = () => setTrackSound(t.id, sound.value);
    sounds.append(
      sound,
      button("Hear", () => auditionTrack(t.id), `Audition ${t.name} sound`),
      button("MIDI", () => exportTrackStem(t.id), `Export ${t.name} MIDI stem`),
    );
    head.append(headRow, sounds, controls);
    row.append(head);
    const lane = document.createElement("div");
    lane.className = "lane";
    lane.ondblclick = (e) => {
      if (e.target !== lane) return;
      const bar = Math.max(
        0,
        Math.min(
          7,
          Math.floor(
            ((e.clientX - lane.getBoundingClientRect().left) /
              lane.clientWidth) *
              8,
          ),
        ),
      );
      const id = P.id();
      edit((p) =>
        p.clips.push({
          id,
          trackId: t.id,
          name: t.name,
          startTick: bar * P.BAR,
          lengthTicks: P.BAR,
          notes: [],
        }),
      );
      if (project().clips.some((c) => c.id === id)) {
        selectedClip = id;
        selectedNote = null;
        selectedNotes.clear();
        render();
      }
    };
    p.clips
      .filter((c) => c.trackId === t.id)
      .forEach((c) => {
        const b = button(
          c.name,
          () => {
            stop();
            selectedClip = c.id;
            selectedNote = null;
            selectedNotes.clear();
            candidate = null;
            audition = false;
            render();
          },
          `Edit ${c.name} at bar ${c.startTick / P.BAR + 1}`,
        );
        b.className = "clip" + (c.id === selectedClip ? " selected" : "");
        b.style.left = `${(c.startTick / p.lengthTicks) * 100}%`;
        b.style.width = `${(c.lengthTicks / p.lengthTicks) * 100}%`;
        b.style.background = t.color;
        const count = document.createElement("small");
        count.textContent = `${c.notes.length} notes`;
        b.append(count);
        if (c.notes.length) {
          const preview = document.createElement("div");
          preview.className = "clip-preview";
          preview.setAttribute("aria-hidden", "true");
          const minP = Math.min(...c.notes.map((n) => n.pitch));
          const maxP = Math.max(...c.notes.map((n) => n.pitch));
          const spanP = Math.max(12, maxP - minP);
          c.notes.slice(0, 64).forEach((n) => {
            const dot = document.createElement("span");
            dot.className = "clip-note";
            dot.style.left = `${(n.startTick / c.lengthTicks) * 100}%`;
            dot.style.width = `${Math.max(2, (n.durationTicks / c.lengthTicks) * 100)}%`;
            dot.style.bottom = `${((n.pitch - minP) / spanP) * 11}px`;
            preview.append(dot);
          });
          b.append(preview);
        }
        const handle = document.createElement("span");
        handle.className = "resize-handle";
        handle.title = "Resize clip";
        handle.setAttribute("aria-hidden", "true");
        b.append(handle);
        bindDrag(b, (event) => {
          const resize = event.target === handle;
          const width = lane.getBoundingClientRect().width;
          const find = (p) => p.clips.find((x) => x.id === c.id);
          return {
            select() {
              selectedClip = c.id;
              selectedNote = null;
              selectedNotes.clear();
              candidate = null;
            },
            update(p, dx) {
              Object.assign(
                find(p),
                P.clipGesture(
                  c,
                  p.lengthTicks,
                  (dx / width) * p.lengthTicks,
                  resize,
                ),
              );
            },
            preview(p) {
              const next = find(p);
              b.style.left = `${(next.startTick / p.lengthTicks) * 100}%`;
              b.style.width = `${(next.lengthTicks / p.lengthTicks) * 100}%`;
            },
            apply(p, next) {
              Object.assign(find(p), find(next));
            },
          };
        });
        lane.append(b);
      });
    row.append(lane);
    $("arrangement").append(row);
  });
  const c = clip();
  $("editor-controls").hidden = !c;
  $("piano").replaceChildren();
  noteElements.clear();
  if (c) {
    $("clip-title").textContent = c.name;
    $("clip-start").value = c.startTick / P.BAR + 1;
    $("clip-length").value = c.lengthTicks / P.BAR;
    $("clip-start").max = 9 - c.lengthTicks / P.BAR;
    $("clip-length").max = 8 - c.startTick / P.BAR;
    const notes = audition && candidate ? candidate.clip.notes : c.notes,
      pitches = notes.map((n) => n.pitch);
    const low = Math.max(0, Math.min(48, ...pitches) - 2),
      high = Math.min(127, Math.max(72, ...pitches) + 2);
    const laneWidth = Math.max(640, (c.lengthTicks / 120) * 32);
    const stepPx = laneWidth / (c.lengthTicks / 120);
    $("piano").style.width = `${laneWidth + 52}px`;
    $("piano").style.setProperty?.("--step-px", `${stepPx}px`);
    for (let pitch = high; pitch >= low; pitch--) {
      const row = document.createElement("div");
      row.className = "piano-row" + (inScale(pitch, p.key) ? " in-scale" : "");
      const key = button(
        noteName(pitch),
        () => previewPitch(pitch),
        `Audition ${noteName(pitch)}`,
      );
      key.className = "key";
      row.append(key);
      const lane = document.createElement("div");
      lane.className = "note-lane";
      lane.onclick = (e) => {
        if (audition || e.target !== lane || Date.now() < dragClickUntil)
          return;
        const rawStart =
          Math.floor(
            (((e.clientX - lane.getBoundingClientRect().left) /
              lane.clientWidth) *
              c.lengthTicks) /
              120,
          ) * 120;
        const start = Math.max(0, Math.min(c.lengthTicks - 120, rawStart));
        const id = P.id();
        edit((p) =>
          p.clips
            .find((x) => x.id === c.id)
            .notes.push({
              id,
              pitch,
              startTick: start,
              durationTicks: Math.min(120, c.lengthTicks - start),
              velocity: 100,
            }),
        );
        if (clip()?.notes.some((n) => n.id === id)) {
          selectNote(id);
          render();
          previewPitch(pitch);
        }
      };
      notes
        .filter((n) => n.pitch === pitch)
        .forEach((n) => {
          const b = button(
            "",
            (event) => {
              selectNote(n.id, Boolean(event?.shiftKey));
              render();
            },
            `${noteName(pitch)}, tick ${n.startTick}, velocity ${n.velocity}`,
          );
          b.className =
            "midi-note" +
            (selectionIds().has(n.id) ? " selected" : "") +
            (isLocked(c.id, n.id) ? " ai-locked" : "") +
            (audition && candidate && n.origin === "modified"
              ? " ai-modified"
              : "") +
            (audition && candidate && n.origin === "generated"
              ? " ai-generated"
              : "");
          b.setAttribute("aria-pressed", String(selectionIds().has(n.id)));
          if (isLocked(c.id, n.id)) {
            b.textContent = "L";
            b.setAttribute(
              "aria-label",
              `${noteName(pitch)}, tick ${n.startTick}, velocity ${n.velocity}, AI locked`,
            );
            b.title = "Protected from AI changes";
          }
          b.style.left = `${(n.startTick / c.lengthTicks) * 100}%`;
          b.style.width = `${(n.durationTicks / c.lengthTicks) * 100}%`;
          b.style.opacity = 0.45 + (n.velocity / 127) * 0.55;
          const handle = document.createElement("span");
          handle.className = "resize-handle";
          handle.title = "Resize note";
          handle.setAttribute("aria-hidden", "true");
          b.append(handle);
          bindDrag(b, (event) => {
            const resize = event.target === handle;
            const ids =
              !resize && selectionIds().has(n.id)
                ? selectionIds()
                : new Set([n.id]);
            const originals = c.notes.filter((note) => ids.has(note.id));
            const width = lane.getBoundingClientRect().width;
            const find = (p) =>
              p.clips
                .find((x) => x.id === c.id)
                .notes.find((x) => x.id === n.id);
            return {
              select() {
                selectedNote = n.id;
                selectedNotes.clear();
                ids.forEach((id) => selectedNotes.add(id));
              },
              update(p, dx, dy) {
                if (resize)
                  Object.assign(
                    find(p),
                    P.noteGesture(
                      n,
                      c.lengthTicks,
                      (dx / width) * c.lengthTicks,
                      0,
                      true,
                    ),
                  );
                else {
                  const moved = P.moveNotes(
                    originals,
                    c.lengthTicks,
                    (dx / width) * c.lengthTicks,
                    -dy / 22,
                  );
                  const target = p.clips.find((x) => x.id === c.id);
                  moved.forEach((note) =>
                    Object.assign(
                      target.notes.find((x) => x.id === note.id),
                      note,
                    ),
                  );
                }
              },
              preview(p) {
                for (const original of originals) {
                  const next = p.clips
                    .find((x) => x.id === c.id)
                    .notes.find((x) => x.id === original.id);
                  const element = noteElements.get(original.id);
                  if (!element) continue;
                  element.style.left = `${(next.startTick / c.lengthTicks) * 100}%`;
                  element.style.width = `${(next.durationTicks / c.lengthTicks) * 100}%`;
                  element.style.transform = `translateY(${(original.pitch - next.pitch) * 22}px)`;
                }
              },
              apply(p, next) {
                const target = p.clips.find((x) => x.id === c.id);
                next.clips
                  .find((x) => x.id === c.id)
                  .notes.filter((note) => ids.has(note.id))
                  .forEach((note) =>
                    Object.assign(
                      target.notes.find((x) => x.id === note.id),
                      note,
                    ),
                  );
              },
            };
          });
          lane.append(b);
          noteElements.set(n.id, b);
        });
      row.append(lane);
      $("piano").append(row);
    }
    const scrollBox = $("piano").parentElement;
    if (scrollBox && typeof scrollBox.scrollTop === "number") {
      const targetPitch = pitches.length
        ? Math.round(pitches.reduce((a, b) => a + b, 0) / pitches.length)
        : project().tracks.find((t) => t.id === c.trackId)?.pitch ?? 60;
      const rowIndex = Math.max(0, high - targetPitch);
      const centerTop = Math.max(
        0,
        rowIndex * 22 - (scrollBox.clientHeight || 300) / 2 + 11,
      );
      scrollBox.scrollTop = centerTop;
    }
  }
  noteFields();
  renderAudioRegions();
  renderTakeControls();
  $("candidate-actions").hidden = !candidate;
  $("audition").textContent = audition ? "Hear Original" : "Hear Variation";
  const aiDisabled = generating || !capabilities?.modes?.variation || !c;
  $("generate").disabled = aiDisabled;
  if ($("generate-takes")) $("generate-takes").disabled = aiDisabled;
  if ($("compose-song")) $("compose-song").disabled = generating || !capabilities;
  if ($("compose-audio")) $("compose-audio").disabled = generating || !capabilities;
  if ($("add-track")) $("add-track").disabled = p.tracks.length >= 15;
  syncTrackEqControls();
  syncReleaseArtwork();
  $("duplicate").disabled = !c;
  $("delete-clip").disabled = !c;
  $("add-note").disabled = !c || audition;
}
function createSvgElement(tag) {
  return document.createElementNS
    ? document.createElementNS("http://www.w3.org/2000/svg", tag)
    : document.createElement(tag);
}
function renderAudioRegions() {
  const container = $("audio-regions");
  if (!container) return;
  container.replaceChildren();
  const regions = project().audioRegions || [];
  if ($("tab-audio-badge"))
    $("tab-audio-badge").textContent = String(regions.length);
  if (!regions.length) {
    const empty = document.createElement("div");
    empty.className = "audio-empty";
    empty.textContent =
      "No audio regions yet. Click Record Mic or Import Audio to capture a waveform region.";
    container.append(empty);
    return;
  }
  regions.forEach((r) => {
    const card = document.createElement("div");
    card.className = "audio-region";
    const top = document.createElement("div");
    top.className = "audio-region-top";
    const nameInput = input("text", r.name, `${r.name} name`, (v) =>
      edit((p) => {
        const target = (p.audioRegions || []).find((x) => x.id === r.id);
        if (target) target.name = v.trim() || r.name;
      }),
    );
    nameInput.maxLength = 64;
    const barLabel = document.createElement("label");
    barLabel.textContent = "Start bar";
    const barInput = input(
      "number",
      Math.floor(r.startTick / P.BAR) + 1,
      `${r.name} start bar`,
      (v) =>
        edit((p) => {
          const target = (p.audioRegions || []).find((x) => x.id === r.id);
          if (target)
            target.startTick = Math.max(0, Math.min(7, Math.round(v) - 1)) * P.BAR;
        }),
      1,
      8,
    );
    barLabel.append(barInput);
    const startLabel = document.createElement("label");
    startLabel.textContent = "Trim start (s)";
    const startInput = input(
      "number",
      r.trimStartSec,
      `${r.name} trim start`,
      (v) =>
        edit((p) => {
          const idx = (p.audioRegions || []).findIndex((x) => x.id === r.id);
          if (idx >= 0)
            p.audioRegions[idx] = P.trimRegion(
              p.audioRegions[idx],
              v,
              p.audioRegions[idx].trimEndSec,
            );
        }),
      0,
      r.durationSec,
    );
    startInput.step = "0.05";
    startLabel.append(startInput);
    const endLabel = document.createElement("label");
    endLabel.textContent = "Trim end (s)";
    const endInput = input(
      "number",
      r.trimEndSec,
      `${r.name} trim end`,
      (v) =>
        edit((p) => {
          const idx = (p.audioRegions || []).findIndex((x) => x.id === r.id);
          if (idx >= 0)
            p.audioRegions[idx] = P.trimRegion(
              p.audioRegions[idx],
              p.audioRegions[idx].trimStartSec,
              v,
            );
        }),
      0.05,
      r.durationSec,
    );
    endInput.step = "0.05";
    endLabel.append(endInput);
    const muteBtn = button(
      "M",
      () =>
        edit((p) => {
          const target = (p.audioRegions || []).find((x) => x.id === r.id);
          if (target) target.muted = !target.muted;
        }),
      `Mute ${r.name}`,
    );
    muteBtn.setAttribute("aria-pressed", String(r.muted));
    const hearBtn = button(
      "Hear",
      () => auditionRegion(r.id),
      `Audition ${r.name}`,
    );
    const wavBtn = button(
      "WAV",
      () => exportRegionWav(r.id),
      `Export ${r.name} WAV stem`,
    );
    const delBtn = button(
      "Delete",
      () =>
        edit((p) => {
          p.audioRegions = (p.audioRegions || []).filter((x) => x.id !== r.id);
        }),
      `Delete ${r.name}`,
    );
    const summary = document.createElement("small");
    summary.textContent = `${(r.trimEndSec - r.trimStartSec).toFixed(2)}s / ${r.durationSec.toFixed(2)}s`;
    top.append(
      nameInput,
      barLabel,
      startLabel,
      endLabel,
      summary,
      muteBtn,
      hearBtn,
      wavBtn,
      delBtn,
    );
    const waveWrap = document.createElement("div");
    waveWrap.className = "waveform-wrap";
    const svg = createSvgElement("svg");
    svg.setAttribute("class", "waveform-svg");
    svg.setAttribute("viewBox", "0 0 100 32");
    svg.setAttribute("preserveAspectRatio", "none");
    const peaks = r.peaks.length ? r.peaks : [0.05];
    const startFrac = r.trimStartSec / r.durationSec;
    const endFrac = r.trimEndSec / r.durationSec;
    const step = 100 / peaks.length;
    peaks.forEach((peak, idx) => {
      const frac = idx / peaks.length;
      const inTrim = frac >= startFrac && frac <= endFrac;
      const h = Math.max(1.5, peak * 28);
      const rect = createSvgElement("rect");
      rect.setAttribute("x", String((idx * step).toFixed(2)));
      rect.setAttribute("y", String(((32 - h) / 2).toFixed(2)));
      rect.setAttribute("width", String(Math.max(0.5, step * 0.72).toFixed(2)));
      rect.setAttribute("height", String(h.toFixed(2)));
      rect.setAttribute("fill", inTrim ? "#54cbb1" : "#494b4e");
      svg.append(rect);
    });
    waveWrap.append(svg);
    card.append(top, waveWrap);
    container.append(card);
  });
}
// --- IndexedDB Offline Audio Persistence (PWA v3) ---
function openAudioDb() {
  return new Promise((resolve, reject) => {
    if (!globalThis.indexedDB) {
      resolve(null);
      return;
    }
    const req = globalThis.indexedDB.open("cs-music-platform-audio-v3", 1);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains("audio"))
        req.result.createObjectStore("audio");
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
async function persistAudioBuffer(regionId, buffer) {
  try {
    const db = await openAudioDb();
    if (!db || !buffer?.getChannelData) return;
    const channels = [];
    const count = Math.max(1, buffer.numberOfChannels || 1);
    for (let i = 0; i < count; i++) channels.push(buffer.getChannelData(i));
    const wavBytes = P.encodeWav(channels, buffer.sampleRate || 44100, {
      title: regionId,
    });
    const tx = db.transaction("audio", "readwrite");
    tx.objectStore("audio").put(wavBytes.buffer, regionId);
  } catch {
    // IndexedDB unavailable (private mode / headless); keep in memory.
  }
}
async function restorePersistedAudioBuffers() {
  try {
    const db = await openAudioDb();
    if (!db) return;
    const regions = project().audioRegions || [];
    for (const r of regions) {
      if (audioBuffers.has(r.id)) continue;
      const raw = await new Promise((resolve) => {
        const tx = db.transaction("audio", "readonly");
        const req = tx.objectStore("audio").get(r.id);
        req.onsuccess = () => resolve(req.result || null);
        req.onerror = () => resolve(null);
      });
      if (raw) {
        ensureAudio();
        const decoded = await audio.decodeAudioData(raw.slice(0));
        audioBuffers.set(r.id, decoded);
      }
    }
  } catch {
    // Ignore storage decode errors.
  }
}
function addAudioRegionFromBuffer(name, buffer, startTick = 0) {
  const channelData = buffer.getChannelData(0);
  const durationSec = Number(
    (buffer.duration || channelData.length / (buffer.sampleRate || 44100)).toFixed(3),
  );
  const region = {
    id: P.id(),
    name: name.slice(0, 64) || "Audio Take",
    startTick,
    durationSec: Math.max(0.05, durationSec),
    trimStartSec: 0,
    trimEndSec: Math.max(0.05, durationSec),
    volume: 0.85,
    muted: false,
    peaks: P.computePeaks(channelData, 96),
  };
  audioBuffers.set(region.id, buffer);
  persistAudioBuffer(region.id, buffer);
  edit((p) => {
    if (!Array.isArray(p.audioRegions)) p.audioRegions = [];
    p.audioRegions.push(region);
  });
  status(`Added audio region: ${region.name} (${region.durationSec.toFixed(2)}s).`);
  return region;
}
async function auditionRegion(regionId) {
  stop();
  const region = (project().audioRegions || []).find((r) => r.id === regionId);
  const buffer = audioBuffers.get(regionId);
  if (!region) return;
  if (!buffer) {
    status("Audio buffer is not loaded in memory for this region.");
    return;
  }
  try {
    ensureAudio();
    await audio.resume();
    const src = audio.createBufferSource();
    const gain = audio.createGain();
    src.buffer = buffer;
    gain.gain.value = region.volume;
    src.connect(gain);
    gain.connect(master);
    const dur = Math.max(0.05, region.trimEndSec - region.trimStartSec);
    src.start(audio.currentTime, region.trimStartSec, dur);
    voices.add(src);
    src.onended = () => {
      voices.delete(src);
      src.disconnect();
      gain.disconnect();
    };
    status(`Auditioning ${region.name} (${dur.toFixed(2)}s).`);
  } catch {
    status("Could not audition audio region.");
  }
}
function sliceBufferChannels(buffer, trimStartSec, trimEndSec) {
  const sr = buffer.sampleRate || 44100;
  const startSample = Math.max(0, Math.floor(trimStartSec * sr));
  const endSample = Math.min(buffer.length, Math.ceil(trimEndSec * sr));
  const count = Math.max(1, buffer.numberOfChannels || 1);
  const channels = [];
  for (let c = 0; c < count; c++) {
    channels.push(buffer.getChannelData(c).slice(startSample, endSample));
  }
  return { channels, sampleRate: sr };
}
function exportRegionWav(regionId) {
  const p = project();
  const region = (p.audioRegions || []).find((r) => r.id === regionId);
  const buffer = audioBuffers.get(regionId);
  if (!region) return;
  if (!buffer) {
    status("Cannot export WAV: audio buffer is not loaded in this session.");
    return;
  }
  const { channels, sampleRate } = sliceBufferChannels(
    buffer,
    region.trimStartSec,
    region.trimEndSec,
  );
  const meta = P.sessionMeta(p);
  const bytes = P.encodeWav(channels, sampleRate, {
    title: region.name,
    bpm: meta.bpm,
    key: meta.key,
    style: meta.style,
  });
  const slug =
    region.name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "audio-region";
  download(bytes, `${slug}.wav`, "audio/wav");
  status(`Exported WAV stem: ${slug}.wav.`);
}
async function toggleRecording() {
  if (recording && mediaRecorder) {
    mediaRecorder.stop();
    recording = false;
    $("record-mic").textContent = "Record Mic";
    $("record-mic").classList.remove("recording-active");
    $("recording-status").textContent = "Processing...";
    return;
  }
  if (!globalThis.navigator?.mediaDevices?.getUserMedia || !globalThis.MediaRecorder) {
    status("Microphone recording is not supported in this browser.");
    return;
  }
  try {
    ensureAudio();
    await audio.resume();
    mediaStream = await globalThis.navigator.mediaDevices.getUserMedia({
      audio: true,
    });
    recordedChunks = [];
    mediaRecorder = new globalThis.MediaRecorder(mediaStream);
    mediaRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) recordedChunks.push(e.data);
    };
    mediaRecorder.onstop = async () => {
      mediaStream?.getTracks().forEach((t) => t.stop());
      mediaStream = null;
      try {
        const blob = new Blob(recordedChunks, {
          type: mediaRecorder.mimeType || "audio/webm",
        });
        const decoded = await audio.decodeAudioData(await blob.arrayBuffer());
        const takeNumber = (project().audioRegions || []).length + 1;
        addAudioRegionFromBuffer(`Mic Take ${takeNumber}`, decoded, 0);
        $("recording-status").textContent = "Idle";
      } catch {
        $("recording-status").textContent = "Idle";
        status("Could not decode recorded audio.");
      }
    };
    mediaRecorder.start();
    recording = true;
    $("record-mic").textContent = "Stop Recording";
    $("record-mic").classList.add("recording-active");
    $("recording-status").textContent = "Recording...";
    status("Recording from microphone...");
  } catch {
    recording = false;
    $("recording-status").textContent = "Idle";
    status("Microphone access was denied or unavailable.");
  }
}
async function renderOfflineWav(options = {}) {
  if (!globalThis.OfflineAudioContext)
    throw new Error("Offline audio rendering is not supported in this browser.");
  const p = project();
  const sampleRate = 44100;
  const secondsPerTick = 60 / p.bpm / P.PPQ;
  const totalSec = p.lengthTicks * secondsPerTick;
  const ctx = new globalThis.OfflineAudioContext(
    2,
    Math.ceil(totalSec * sampleRate),
    sampleRate,
  );
  const offlineMaster = ctx.createGain();
  offlineMaster.gain.value = 0.5;
  if (limiterEnabled && ctx.createDynamicsCompressor) {
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = limiterThreshold;
    comp.knee.value = 4;
    comp.ratio.value = 12;
    comp.attack.value = 0.003;
    comp.release.value = 0.12;
    offlineMaster.connect(comp);
    comp.connect(ctx.destination);
  } else {
    offlineMaster.connect(ctx.destination);
  }
  const solo = p.tracks.some((t) => t.solo);
  const tracks = options.trackId
    ? p.tracks.filter((t) => t.id === options.trackId)
    : p.tracks;
  tracks.forEach((t) => {
    if (!options.trackId && (t.muted || (solo && !t.solo))) return;
    if (!t.volume) return;
    p.clips
      .filter((c) => c.trackId === t.id)
      .forEach((c) => {
        c.notes.forEach((n) => {
          const start = (c.startTick + n.startTick) * secondsPerTick;
          const dur = Math.max(0.02, n.durationTicks * secondsPerTick);
          if (t.role === "drums") {
            triggerDrum(ctx, offlineMaster, n.pitch, n.velocity, t.volume, t.pan, start);
            return;
          }
          triggerInstrument(ctx, offlineMaster, t, n, start, dur);
        });
      });
  });
  if (!options.trackId) {
    (p.audioRegions || []).forEach((r) => {
      if (r.muted || !r.volume) return;
      const buf = audioBuffers.get(r.id);
      if (!buf) return;
      const src = ctx.createBufferSource();
      const gain = ctx.createGain();
      src.buffer = buf;
      gain.gain.value = r.volume;
      src.connect(gain);
      gain.connect(offlineMaster);
      const start = r.startTick * secondsPerTick;
      const dur = Math.min(totalSec - start, r.trimEndSec - r.trimStartSec);
      if (dur > 0) src.start(start, r.trimStartSec, dur);
    });
  }
  const rendered = await ctx.startRendering();
  const meta = P.sessionMeta(p);
  return P.encodeWav(
    [rendered.getChannelData(0), rendered.getChannelData(1)],
    sampleRate,
    {
      title: options.title || meta.name,
      bpm: meta.bpm,
      key: meta.key,
      style: meta.style,
    },
  );
}
async function exportWavMix() {
  try {
    status("Rendering WAV mix...");
    const bytes = await renderOfflineWav();
    download(bytes, "session-mix.wav", "audio/wav");
    status("Exported WAV mix with tempo & key metadata.");
  } catch (e) {
    status(e.message);
  }
}
async function exportWavStems() {
  try {
    const p = project();
    status("Rendering WAV stems...");
    let count = 0;
    for (const t of p.tracks) {
      const slug =
        t.name
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "-")
          .replace(/^-|-$/g, "") || "track";
      const bytes = await renderOfflineWav({ trackId: t.id, title: t.name });
      download(bytes, `${slug}-stem.wav`, "audio/wav");
      count++;
    }
    for (const r of p.audioRegions || []) {
      if (!audioBuffers.has(r.id)) continue;
      exportRegionWav(r.id);
      count++;
    }
    status(`Exported ${count} WAV audio stems with session metadata.`);
  } catch (e) {
    status(e.message);
  }
}
const scaleIntervals = {
  major: [0, 2, 4, 5, 7, 9, 11],
  minor: [0, 2, 3, 5, 7, 8, 10],
};
const tonicOffsets = {
  C: 0,
  "C#": 1,
  D: 2,
  "D#": 3,
  E: 4,
  F: 5,
  "F#": 6,
  G: 7,
  "G#": 8,
  A: 9,
  "A#": 10,
  B: 11,
};
function inScale(pitch, key) {
  const root = tonicOffsets[key?.tonic] ?? 0;
  const intervals = scaleIntervals[key?.scale] || scaleIntervals.major;
  return intervals.includes(((pitch - root) % 12 + 12) % 12);
}
function aiDiffSummary(cand) {
  if (!cand?.clip?.notes) return "";
  const modified = cand.clip.notes.filter((n) => n.origin === "modified").length;
  const generated = cand.clip.notes.filter((n) => n.origin === "generated").length;
  const removed = (cand.removedNotes || []).length;
  const parts = [];
  if (modified) parts.push(`${modified} modified`);
  if (generated) parts.push(`${generated} added`);
  if (removed) parts.push(`${removed} removed`);
  return parts.length ? parts.join(" · ") : "No changes";
}
function renderTakeControls() {
  const tabs = $("take-tabs");
  const diff = $("ai-diff");
  if (diff) diff.textContent = candidate ? aiDiffSummary(candidate) : "";
  if (!tabs) return;
  tabs.replaceChildren();
  if (takes.length <= 1) return;
  takes.forEach((take, idx) => {
    const b = button(
      `Take ${idx + 1}`,
      () => {
        activeTakeIndex = idx;
        candidate = take.candidate;
        render();
        status(`Viewing Take ${idx + 1} (Seed ${take.seed}): ${aiDiffSummary(candidate)}.`);
      },
      `Switch to Take ${idx + 1} (Seed ${take.seed})`,
    );
    b.setAttribute("aria-pressed", String(idx === activeTakeIndex));
    tabs.append(b);
  });
}
function noteName(p) {
  return (
    ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][p % 12] +
    (Math.floor(p / 12) - 1)
  );
}
function setTrackSound(trackId, wave) {
  edit((p) => {
    p.tracks.find((t) => t.id === trackId).wave = wave;
  });
}
async function auditionTrack(trackId) {
  stop();
  const token = generation;
  const track = project().tracks.find((t) => t.id === trackId);
  if (!track) return;
  if (!track.volume) {
    status("Raise this track's volume to audition its sound.");
    return;
  }
  try {
    ensureAudio();
    await audio.resume();
    if (generation !== token) return;
    const notes = project()
      .clips.filter((c) => c.trackId === trackId)
      .flatMap((c) => c.notes);
    const pitch = notes[0]?.pitch ?? track.pitch;
    voice(track, { pitch, velocity: 100 }, audio.currentTime, 0.6);
    const end = audio.currentTime + 0.65;
    const draw = () => {
      if (generation !== token) return;
      updateMeter();
      if (audio.currentTime < end) frame = requestAnimationFrame(draw);
      else {
        $("meter").value = 0;
        $("level").textContent = "Silence";
      }
    };
    draw();
    status(`Auditioning ${track.name}: ${noteName(pitch)}.`);
  } catch {
    status("Audio could not start. Try auditioning again.");
  }
}
function noteFields() {
  const n = clip()?.notes.find((n) => n.id === selectedNote);
  $("note-fields").disabled = !n || audition;
  const ids = selectionIds();
  $("selection-count").textContent = `${ids.size} selected`;
  $("delete-note").textContent = ids.size > 1 ? "Delete Notes" : "Delete Note";
  $("duplicate-notes").disabled = !ids.size || audition;
  $("select-all").disabled = !clip()?.notes.length || audition;
  $("lock-note").checked = Boolean(n && isLocked(selectedClip, n.id));
  const count =
    clip()?.notes.filter((note) => isLocked(selectedClip, note.id)).length || 0;
  $("lock-count").textContent = `${count} protected`;
  $("clear-locks").disabled = !count || audition;
  if (n)
    for (const [el, key] of [
      ["note-pitch", "pitch"],
      ["note-start", "startTick"],
      ["note-duration", "durationTicks"],
      ["note-velocity", "velocity"],
    ])
      $(el).value = n[key];
}
function aiOptions() {
  return {
    amount: Number($("amount").value) / 100,
    preserve: $("preserve").value,
    quantizeTicks: Number($("quantize").value),
    locks: (clip()?.notes || [])
      .filter((n) => isLocked(selectedClip, n.id))
      .map((n) => ({ clipId: selectedClip, noteId: n.id }))
      .sort((a, b) => a.noteId.localeCompare(b.noteId)),
  };
}
const currentRequest = () => P.request(project(), selectedClip, aiOptions());
async function jsonFetch(path, options = {}) {
  const controller = new AbortController(),
    timeout = setTimeout(() => controller.abort(), 5000);
  try {
    const res = await fetch(api + path, {
      ...options,
      signal: controller.signal,
    });
    let data = null;
    try {
      data = await res.json();
    } catch {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      throw new Error("Invalid JSON response.");
    }
    if (!res.ok)
      throw new Error(
        Array.isArray(data?.detail)
          ? data.detail.map((e) => e.msg).join("; ")
          : data?.detail || `HTTP ${res.status}`,
      );
    return data;
  } finally {
    clearTimeout(timeout);
  }
}
async function connect() {
  try {
    const caps = await jsonFetch("/v2/capabilities");
    if (caps.ppq !== 480 || !caps.modes?.variation)
      throw new Error("Incompatible service.");
    const wasOffline = !capabilities;
    capabilities = caps;
    $("preserve").replaceChildren(
      ...caps.modes.variation.preserve.map(
        (v) =>
          new Option(
            {
              none: "Free",
              pitches: "Rhythm",
              rhythm: "Melody",
              both: "Dynamics",
            }[v] || v,
            v,
          ),
      ),
    );
    $("quantize").replaceChildren(
      ...caps.quantizeTicks.map((v) => new Option(`${v} ticks`, v)),
    );
    $("quantize").value = "120";
    $("preserve").disabled = false;
    $("quantize").disabled = false;
    $("backend-status").textContent = caps.models
      .map((m) => `${m.id} ${m.version}`)
      .join(", ");
    render();
    loadPlatforms();
    if (wasOffline && $("status").textContent?.startsWith("AI offline"))
      status("AI connected.");
  } catch (e) {
    capabilities = null;
    $("backend-status").textContent = "Offline";
    render();
    status("AI offline. Editing, saving and export remain available.");
  }
}
function parseSeedInput() {
  const raw = $("ai-seed")?.value?.trim?.() || "";
  if (!raw) return undefined;
  const num = Number(raw);
  if (!Number.isInteger(num) || num < 0 || num > 4294967295)
    throw new Error("Seed must be an integer between 0 and 4294967295.");
  return num;
}
async function generate(seedOverride) {
  if ($("generate").disabled) return;
  const baseRequest = currentRequest(),
    snapshot = JSON.stringify(baseRequest);
  let seed;
  try {
    seed = seedOverride !== undefined ? seedOverride : parseSeedInput();
  } catch (e) {
    status(e.message);
    return;
  }
  const payload = seed !== undefined ? { ...baseRequest, seed } : baseRequest;
  generating = true;
  $("generate").disabled = true;
  if ($("generate-takes")) $("generate-takes").disabled = true;
  status("Generating variation...");
  try {
    const result = await jsonFetch("/v2/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (JSON.stringify(currentRequest()) !== snapshot)
      throw new Error("Source changed. Generate again.");
    const next = result.candidates?.[0];
    P.accept(new P.History(project()), next, baseRequest, currentRequest());
    stop();
    takes = [{ candidate: next, seed: result.seed, warnings: result.warnings }];
    activeTakeIndex = 0;
    candidate = next;
    sourceRequest = baseRequest;
    audition = false;
    if ($("ai-seed") && seed === undefined) $("ai-seed").placeholder = `Last: ${result.seed}`;
    render();
    status(
      `Preview ready. Seed ${result.seed}. ${aiDiffSummary(next)}. ${result.warnings?.join(" ") || ""}`,
    );
  } catch (e) {
    status(e.name === "AbortError" ? "AI request timed out." : e.message);
  } finally {
    generating = false;
    const disabled = !capabilities || !clip();
    $("generate").disabled = disabled;
    if ($("generate-takes")) $("generate-takes").disabled = disabled;
  }
}
async function generateTakes(count = 3) {
  if ($("generate-takes")?.disabled) return;
  const baseRequest = currentRequest(),
    snapshot = JSON.stringify(baseRequest);
  let startSeed;
  try {
    startSeed = parseSeedInput();
  } catch (e) {
    status(e.message);
    return;
  }
  const baseSeed =
    startSeed !== undefined ? startSeed : Math.floor(Math.random() * 1_000_000);
  generating = true;
  $("generate").disabled = true;
  $("generate-takes").disabled = true;
  status(`Generating ${count} takes...`);
  try {
    const results = [];
    for (let i = 0; i < count; i++) {
      const seed = (baseSeed + i) % 4294967295;
      const result = await jsonFetch("/v2/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...baseRequest, seed }),
      });
      if (JSON.stringify(currentRequest()) !== snapshot)
        throw new Error("Source changed. Generate again.");
      const next = result.candidates?.[0];
      P.accept(new P.History(project()), next, baseRequest, currentRequest());
      results.push({ candidate: next, seed: result.seed, warnings: result.warnings });
    }
    stop();
    takes = results;
    activeTakeIndex = 0;
    candidate = results[0].candidate;
    sourceRequest = baseRequest;
    audition = false;
    render();
    status(
      `3 takes ready (Seeds ${results.map((r) => r.seed).join(", ")}). Switch takes to compare.`,
    );
  } catch (e) {
    status(e.name === "AbortError" ? "AI request timed out." : e.message);
  } finally {
    generating = false;
    const disabled = !capabilities || !clip();
    $("generate").disabled = disabled;
    $("generate-takes").disabled = disabled;
  }
}
async function composeSong() {
  const prompt = $("ai-prompt")?.value?.trim?.() || "";
  if (!prompt) {
    status("Enter a song description first (e.g. dreamy lo-fi beat in F minor).");
    return;
  }
  if ($("compose-song")?.disabled) return;
  const bars = Number($("compose-bars")?.value || 4);
  generating = true;
  if ($("compose-song")) $("compose-song").disabled = true;
  $("generate").disabled = true;
  if ($("generate-takes")) $("generate-takes").disabled = true;
  status("Composing full multi-track song...");
  try {
    const data = await jsonFetch("/v2/compose", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, bars }),
    });
    aiLocks.clear();
    candidate = null;
    sourceRequest = null;
    takes = [];
    selectedNote = null;
    selectedNotes.clear();
    edit((p) => P.applyComposition(p, data));
    selectedClip = project().clips[0]?.id || null;
    if (data.fx) {
      if (Number.isFinite(data.fx.reverb)) fxParams.reverb = data.fx.reverb;
      if (Number.isFinite(data.fx.delay)) fxParams.delay = data.fx.delay;
      if (Number.isFinite(data.fx.cutoff)) voiceParams.cutoff = data.fx.cutoff;
      updateFxControls();
      updateVoiceReadouts();
    }
    if ($("release-title")) $("release-title").value = data.title;
    if ($("release-genre")) $("release-genre").value = data.genre;
    render();
    status(
      `Composed "${data.title}" (${data.genre}, ${data.bpm} BPM, ${data.key.tonic} ${data.key.scale}, ${data.bars} bars). Undo restores previous session.`,
    );
  } catch (e) {
    status(e.name === "AbortError" ? "Compose request timed out." : e.message);
  } finally {
    generating = false;
    render();
  }
}
async function composeAudioStem() {
  const prompt = $("ai-prompt")?.value?.trim?.() || "";
  if (!prompt) {
    status("Enter a song prompt first to render an AI Audio Stem.");
    return;
  }
  if ($("compose-audio")?.disabled) return;
  const bars = Number($("compose-bars")?.value || 4);
  generating = true;
  if ($("compose-audio")) $("compose-audio").disabled = true;
  if ($("compose-song")) $("compose-song").disabled = true;
  status("Rendering AI audio stem & vocal hook...");
  try {
    const data = await jsonFetch("/v2/compose-audio", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, bars }),
    });
    if ($("ai-lyrics")) {
      $("ai-lyrics").textContent = `${data.lyrics}\n\n— Provider: ${data.provider} (${data.bpm} BPM · ${data.key.tonic} ${data.key.scale})`;
      $("ai-lyrics").hidden = false;
    }
    const binary = atob(data.audioBase64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    ensureAudio();
    const decoded = await audio.decodeAudioData(bytes.buffer.slice(0));
    addAudioRegionFromBuffer(data.title, decoded, 0);
    selectDockTab("panel-recording");
    status(
      `Rendered AI audio stem "${data.title}" (${data.durationSec}s via ${data.provider}) into Audio & Waveforms.`,
    );
  } catch (e) {
    status(e.name === "AbortError" ? "AI audio render timed out." : e.message);
  } finally {
    generating = false;
    render();
  }
}
function selectedTrack() {
  const c = clip();
  return (
    project().tracks.find((t) => t.id === c?.trackId) || project().tracks[0]
  );
}
function syncTrackEqControls() {
  const t = selectedTrack();
  if (!t) return;
  const eq = t.eq || { low: 0, mid: 0, high: 0 };
  if ($("eq-track-label")) $("eq-track-label").textContent = `Track EQ (${t.name})`;
  for (const band of ["low", "mid", "high"]) {
    if ($(`eq-${band}`)) $(`eq-${band}`).value = eq[band] || 0;
    if ($(`eq-${band}-val`))
      $(`eq-${band}-val`).textContent = `${eq[band] > 0 ? "+" : ""}${eq[band] || 0} dB`;
  }
  if ($("master-limiter"))
    $("master-limiter").setAttribute("aria-pressed", String(limiterEnabled));
  if ($("limiter-threshold-val"))
    $("limiter-threshold-val").textContent = `${limiterThreshold} dB`;
}
function updateFxControls() {
  if ($("fx-reverb")) $("fx-reverb").value = Math.round(fxParams.reverb * 100);
  if ($("fx-reverb-val"))
    $("fx-reverb-val").textContent = `${Math.round(fxParams.reverb * 100)}%`;
  if ($("fx-delay")) $("fx-delay").value = Math.round(fxParams.delay * 100);
  if ($("fx-delay-val"))
    $("fx-delay-val").textContent = `${Math.round(fxParams.delay * 100)}%`;
  if ($("voice-cutoff")) $("voice-cutoff").value = voiceParams.cutoff;
  if (reverbSend) reverbSend.gain.value = fxParams.reverb * 0.45;
  if (delaySend) delaySend.gain.value = fxParams.delay * 0.35;
}
function syncReleaseArtwork() {
  const title = $("release-title")?.value?.trim?.() || project().name;
  const artist = $("release-artist")?.value?.trim?.() || "Independent Artist";
  if ($("release-art-title")) $("release-art-title").textContent = title;
  if ($("release-art-artist")) $("release-art-artist").textContent = artist;
}
function releaseFormState() {
  return {
    title: $("release-title")?.value?.trim?.() || project().name,
    artist: $("release-artist")?.value?.trim?.() || "Independent Artist",
    album: $("release-album")?.value?.trim?.() || "Single",
    genre: $("release-genre")?.value?.trim?.() || project().style,
    credits: $("release-credits")?.value?.trim?.() || "Produced in CS Music Platform",
    explicit: Boolean($("release-explicit")?.checked),
    referenceTrack: activeReferenceTrack,
  };
}
async function renderReleasePreview() {
  try {
    if ($("release-status")) $("release-status").textContent = "Rendering master...";
    status("Rendering master WAV preview for Release Studio...");
    const bytes = await renderOfflineWav({ title: releaseFormState().title });
    if (releaseAudioUrl && globalThis.URL?.revokeObjectURL)
      URL.revokeObjectURL(releaseAudioUrl);
    releaseAudioUrl = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
    if ($("release-player")) $("release-player").src = releaseAudioUrl;
    if ($("release-status"))
      $("release-status").textContent = `Master ready (${(bytes.length / 1048576).toFixed(2)} MB WAV)`;
    status("Master preview ready in Release Studio player.");
    return bytes;
  } catch (e) {
    if ($("release-status")) $("release-status").textContent = "Render failed";
    status(e.message);
    return null;
  }
}
async function exportReleasePack() {
  const bytes = await renderReleasePreview();
  if (!bytes) return;
  const manifest = P.releaseManifest(project(), releaseFormState());
  const slug =
    manifest.release.title
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "release";
  download(bytes, `${slug}-master.wav`, "audio/wav");
  download(
    JSON.stringify(manifest, null, 2),
    `${slug}-release-manifest.json`,
    "application/json",
  );
  status(
    `Exported distribution pack (${slug}-master.wav + ${slug}-release-manifest.json) ready for Apple Music / Spotify / SoundCloud / YouTube Music.`,
  );
}
async function loadPlatforms() {
  const list = $("platform-list");
  if (!list) return;
  try {
    const data = await jsonFetch("/v2/platforms");
    list.replaceChildren();
    (data.platforms || []).forEach((plat) => {
      const row = document.createElement("div");
      row.className = "platform-item";
      const label = document.createElement("span");
      label.textContent = plat.name;
      label.title = plat.note || "";
      const pill = document.createElement("span");
      pill.className = "platform-pill" + (plat.connected ? " live" : "");
      pill.textContent = plat.connected
        ? plat.mode === "built-in"
          ? "Built-in"
          : plat.mode === "regional-hub"
            ? plat.region || "Regional Live"
            : "Live"
        : "OAuth Ready";
      row.append(label, pill);
      list.append(row);
    });
  } catch {
    list.replaceChildren();
    const msg = document.createElement("small");
    msg.textContent = "Connect AI backend (:8001) to view live platform connectors.";
    list.append(msg);
  }
}
async function searchPlatforms() {
  const q = $("platform-search-input")?.value?.trim?.() || "";
  const source = $("platform-source")?.value || "apple-music";
  const country = $("platform-country")?.value || "US";
  const container = $("platform-results");
  if (!q || !container) return;
  status(`Searching ${source} (${country}) catalog for "${q}"...`);
  try {
    const data = await jsonFetch(
      `/v2/platforms/search?q=${encodeURIComponent(q)}&source=${encodeURIComponent(source)}&country=${encodeURIComponent(country)}&limit=6`,
    );
    container.replaceChildren();
    const items = data.results || [];
    if (!items.length) {
      const empty = document.createElement("small");
      empty.textContent = "No matching tracks found.";
      container.append(empty);
      status("No matching reference tracks found.");
      return;
    }
    items.forEach((item) => {
      const card = document.createElement("div");
      card.className = "ref-track";
      if (item.artworkUrl) {
        const img = document.createElement("img");
        img.src = item.artworkUrl;
        img.alt = `${item.title} cover`;
        card.append(img);
      }
      const meta = document.createElement("div");
      meta.className = "ref-meta";
      const title = document.createElement("strong");
      title.textContent = item.title;
      const details = [
        item.artist,
        item.genre || null,
        item.bpm ? `${item.bpm} BPM` : null,
      ].filter(Boolean);
      const sub = document.createElement("span");
      sub.textContent = details.join(" · ");
      meta.append(title, sub);
      card.append(meta);
      if (item.previewUrl) {
        const prev = document.createElement("audio");
        prev.controls = true;
        prev.src = item.previewUrl;
        prev.setAttribute("aria-label", `Preview ${item.title}`);
        card.append(prev);
      }
      const matchBtn = button(
        "Match Vibe",
        () => {
          activeReferenceTrack = {
            title: item.title,
            artist: item.artist,
            genre: item.genre,
            bpm: item.bpm || null,
            source: item.source || source,
            trackUrl: item.trackUrl,
          };
          const bpmText = item.bpm ? ` at ${item.bpm} bpm` : "";
          if ($("ai-prompt"))
            $("ai-prompt").value = `${item.genre || "balanced"} groove${bpmText} inspired by ${item.artist} - ${item.title}`;
          if ($("release-genre") && item.genre) $("release-genre").value = item.genre;
          selectDockTab("panel-ai");
          status(`Loaded "${item.title}" vibe${bpmText} into AI Song Composer.`);
        },
        `Use ${item.title} vibe in AI Composer`,
      );
      card.append(matchBtn);
      container.append(card);
    });
    status(`Found ${items.length} reference tracks from ${source}.`);
  } catch (e) {
    status(`Catalog search unavailable: ${e.message}`);
  }
}
function ensureAudio() {
  if (audio) return;
  audio = new AudioContext();
  master = audio.createGain();
  master.gain.value = masterVolume;
  analyser = audio.createAnalyser();
  analyser.fftSize = 256;
  samples = new Float32Array(256);
  freqBins = new Uint8Array(analyser.frequencyBinCount || 128);
  master.connect(analyser);
  if (audio.createDelay) {
    const delayNode = audio.createDelay(1.0);
    delayNode.delayTime.value = 0.28;
    const feedback = audio.createGain();
    feedback.gain.value = 0.32;
    delaySend = audio.createGain();
    delaySend.gain.value = fxParams.delay * 0.35;
    master.connect(delaySend);
    delaySend.connect(delayNode);
    delayNode.connect(feedback);
    feedback.connect(delayNode);
    delayNode.connect(analyser);
  }
  if (audio.createConvolver && audio.createBuffer) {
    const sr = audio.sampleRate || 44100;
    const len = Math.floor(sr * 1.4);
    const ir = audio.createBuffer(2, len, sr);
    for (let ch = 0; ch < 2; ch++) {
      const data = ir.getChannelData(ch);
      for (let i = 0; i < len; i++)
        data[i] = (Math.random() * 2 - 1) * (1 - i / len) ** 2.4;
    }
    const convolver = audio.createConvolver();
    convolver.buffer = ir;
    reverbSend = audio.createGain();
    reverbSend.gain.value = fxParams.reverb * 0.45;
    master.connect(reverbSend);
    reverbSend.connect(convolver);
    convolver.connect(analyser);
  }
  if (audio.createDynamicsCompressor) {
    limiterNode = audio.createDynamicsCompressor();
    limiterNode.threshold.value = limiterEnabled ? limiterThreshold : 0;
    limiterNode.knee.value = 4;
    limiterNode.ratio.value = limiterEnabled ? 12 : 1;
    limiterNode.attack.value = 0.003;
    limiterNode.release.value = 0.12;
    analyser.connect(limiterNode);
    limiterNode.connect(audio.destination);
  } else {
    analyser.connect(audio.destination);
  }
}
function triggerDrum(ctx, destination, pitch, velocity, volume, panVal, time) {
  const amp = ((volume * velocity) / 127) * 0.48;
  if (!amp) return;
  const pan = ctx.createStereoPanner();
  pan.pan.value = panVal;
  pan.connect(destination);
  if (pitch <= 37) {
    // Punchy synthesized Kick
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = "sine";
    if (osc.frequency.setValueAtTime && osc.frequency.exponentialRampToValueAtTime) {
      osc.frequency.setValueAtTime(150, time);
      osc.frequency.exponentialRampToValueAtTime(42, time + 0.14);
    } else {
      osc.frequency.value = 60;
    }
    g.gain.setValueAtTime(amp, time);
    g.gain.linearRampToValueAtTime(0.0001, time + 0.22);
    osc.connect(g);
    g.connect(pan);
    osc.start(time);
    osc.stop(time + 0.23);
    if (ctx === audio) voices.add(osc);
    osc.onended = () => {
      voices.delete(osc);
      osc.disconnect();
      g.disconnect();
      pan.disconnect();
    };
    return;
  }
  const isSnare = pitch === 38 || pitch === 40;
  const isClap = pitch === 39;
  const isOpenHat = pitch === 46 || pitch > 44;
  const dur = isSnare ? 0.16 : isClap ? 0.14 : isOpenHat ? 0.24 : 0.055;
  if (ctx.createBuffer && ctx.createBufferSource) {
    const sr = ctx.sampleRate || 44100;
    const buf = ctx.createBuffer(1, Math.max(1, Math.floor(sr * dur)), sr);
    const data = buf.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    const src = ctx.createBufferSource();
    src.buffer = buf;
    const filter = ctx.createBiquadFilter?.();
    const g = ctx.createGain();
    g.gain.setValueAtTime(amp * (isSnare || isClap ? 0.75 : 0.45), time);
    g.gain.linearRampToValueAtTime(0.0001, time + dur);
    if (filter) {
      filter.type = isSnare || isClap ? "bandpass" : "highpass";
      filter.frequency.value = isSnare ? 1400 : isClap ? 1800 : 7500;
      src.connect(filter);
      filter.connect(g);
    } else {
      src.connect(g);
    }
    g.connect(pan);
    src.start(time);
    if (ctx === audio) voices.add(src);
    src.onended = () => {
      voices.delete(src);
      src.disconnect();
      filter?.disconnect();
      g.disconnect();
      pan.disconnect();
    };
  }
  if (isSnare) {
    const body = ctx.createOscillator();
    const bg = ctx.createGain();
    body.type = "triangle";
    body.frequency.value = 185;
    bg.gain.setValueAtTime(amp * 0.45, time);
    bg.gain.linearRampToValueAtTime(0.0001, time + 0.09);
    body.connect(bg);
    bg.connect(pan);
    body.start(time);
    body.stop(time + 0.1);
    if (ctx === audio) voices.add(body);
    body.onended = () => {
      voices.delete(body);
      body.disconnect();
      bg.disconnect();
    };
  }
}
function playClick(time, accent) {
  if (!audio || !master) return;
  const osc = audio.createOscillator();
  const gain = audio.createGain();
  const dur = accent ? 0.028 : 0.02;
  osc.type = "triangle";
  osc.frequency.value = accent ? 1040 : 720;
  gain.gain.setValueAtTime(accent ? 0.24 : 0.14, time);
  gain.gain.linearRampToValueAtTime(0, time + dur);
  osc.connect(gain);
  gain.connect(master);
  osc.start(time);
  osc.stop(time + dur);
  voices.add(osc);
  osc.onended = () => {
    voices.delete(osc);
    osc.disconnect();
    gain.disconnect();
  };
}
function trackChannel(trackId) {
  const index = project().tracks.findIndex((t) => t.id === trackId);
  if (index < 0) return 0;
  return index >= 9 ? index + 1 : index;
}
function activeMidiOutput() {
  if (!midiAccess || !midiOutputId) return null;
  return midiAccess.outputs?.get?.(midiOutputId) || null;
}
function sendMidiNote(t, n, time, duration) {
  const out = activeMidiOutput();
  if (!out || !t.volume) return;
  const ch = trackChannel(t.id) & 15;
  const nowPerf = globalThis.performance?.now?.() ?? Date.now();
  const offsetMs = audio ? Math.max(0, (time - audio.currentTime) * 1000) : 0;
  const onAt = nowPerf + offsetMs;
  const offAt = onAt + Math.max(20, duration * 1000);
  const vel = Math.max(1, Math.min(127, Math.round(n.velocity * t.volume)));
  try {
    out.send([0x90 | ch, n.pitch & 127, vel], onAt);
    out.send([0x80 | ch, n.pitch & 127, 0], offAt);
  } catch {
    // Ignore transient disconnected port errors; onstatechange updates selection.
  }
}
function sendMidiControls() {
  const out = activeMidiOutput();
  if (!out) return;
  project().tracks.forEach((t) => {
    const ch = trackChannel(t.id) & 15;
    try {
      out.send([0xb0 | ch, 7, Math.round(t.volume * 127)]);
      out.send([0xb0 | ch, 10, Math.round((t.pan + 1) * 63.5)]);
    } catch {
      // Ignore transient MIDI port errors.
    }
  });
}
function allMidiNotesOff() {
  const out = activeMidiOutput();
  if (!out) return;
  project().tracks.forEach((t) => {
    const ch = trackChannel(t.id) & 15;
    try {
      out.send([0xb0 | ch, 123, 0]);
    } catch {
      // Ignore transient MIDI port errors.
    }
  });
}
function refreshMidiOutputs() {
  const select = $("midi-output");
  if (!select) return;
  const outputs = midiAccess ? Array.from(midiAccess.outputs.values()) : [];
  select.replaceChildren(
    new Option("Web Audio only", ""),
    ...outputs.map((port) => new Option(port.name || port.id, port.id)),
  );
  if (midiOutputId && !outputs.some((p) => p.id === midiOutputId))
    midiOutputId = "";
  select.value = midiOutputId;
  select.disabled = !midiAccess;
  $("midi-connect").setAttribute("aria-pressed", String(Boolean(midiAccess)));
}
async function connectMidi() {
  if (!globalThis.navigator?.requestMIDIAccess) {
    status("Web MIDI is not supported in this browser.");
    return;
  }
  try {
    midiAccess = await globalThis.navigator.requestMIDIAccess();
    midiAccess.onstatechange = refreshMidiOutputs;
    refreshMidiOutputs();
    const count = midiAccess.outputs.size;
    if (count) {
      const first = midiAccess.outputs.values().next().value;
      if (!midiOutputId && first) {
        midiOutputId = first.id;
        $("midi-output").value = midiOutputId;
      }
      status(
        `Web MIDI ready (${count} output${count === 1 ? "" : "s"} available).`,
      );
    } else {
      status("Web MIDI connected, but no MIDI output devices were found.");
    }
  } catch {
    status("Web MIDI access was denied or unavailable.");
  }
}
function sendBridge(payload) {
  if (!bridgeSocket || bridgeSocket.readyState !== 1) return false;
  try {
    bridgeSocket.send(JSON.stringify(payload));
    return true;
  } catch {
    return false;
  }
}
function sendBridgeSync(state, positionTick = 0) {
  const p = project();
  return sendBridge({
    type: "sync",
    state,
    bpm: p.bpm,
    ppq: P.PPQ,
    positionTick,
    timeSignature: p.timeSignature,
    key: p.key,
    loop: p.loop,
  });
}
function sendBridgeVoice() {
  const t = project().tracks.find((x) => x.id === clip()?.trackId) || project().tracks[0];
  return sendBridge({
    type: "voice",
    trackId: t?.id || null,
    waveform: t?.wave || "sine",
    cutoff: voiceParams.cutoff,
    resonance: voiceParams.resonance,
    attack: voiceParams.attack,
    release: voiceParams.release,
  });
}
function updateVoiceReadouts() {
  if ($("voice-cutoff-val"))
    $("voice-cutoff-val").textContent = `${Math.round(voiceParams.cutoff)} Hz`;
  if ($("voice-resonance-val"))
    $("voice-resonance-val").textContent = `${voiceParams.resonance.toFixed(1)} Q`;
  if ($("voice-attack-val"))
    $("voice-attack-val").textContent = `${Math.round(voiceParams.attack * 1000)} ms`;
  if ($("voice-release-val"))
    $("voice-release-val").textContent = `${Math.round(voiceParams.release * 1000)} ms`;
}
function toggleBridge() {
  if (bridgeSocket) {
    bridgeSocket.close();
    bridgeSocket = null;
    bridgeConnected = false;
    $("bridge-status").textContent = "Disconnected";
    $("bridge-connect").textContent = "Join Jam Room";
    $("bridge-connect").setAttribute("aria-pressed", "false");
    $("bridge-sync").disabled = true;
    if ($("bridge-share-project")) $("bridge-share-project").disabled = true;
    status("Left Jam Room / Native bridge disconnected.");
    return;
  }
  if (!globalThis.WebSocket) {
    status("WebSocket bridge is not supported in this environment.");
    return;
  }
  const room = ($("bridge-room")?.value?.trim?.() || "default").replace(
    /[^a-zA-Z0-9_-]/g,
    "",
  ) || "default";
  try {
    const ws = new globalThis.WebSocket(
      `${bridgeUrl}?room=${encodeURIComponent(room)}`,
    );
    bridgeSocket = ws;
    $("bridge-status").textContent = `Joining ${room}...`;
    ws.onopen = () => {
      bridgeConnected = true;
      $("bridge-status").textContent = `Room ${room} · 1 peer`;
      $("bridge-connect").textContent = "Leave Room";
      $("bridge-connect").setAttribute("aria-pressed", "true");
      $("bridge-sync").disabled = false;
      if ($("bridge-share-project")) $("bridge-share-project").disabled = false;
      sendBridge({
        type: "hello",
        role: "studio",
        name: project().name,
        capabilities: ["midi", "sync", "voice", "project"],
      });
      sendBridgeVoice();
      status(`Joined Jam Room "${room}" on /v2/bridge.`);
    };
    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "peers") {
          const total = msg.connected || 1;
          const plugins = msg.pluginCount || 0;
          $("bridge-status").textContent =
            `Room ${msg.room || room} · ${total} peer${total === 1 ? "" : "s"} (${plugins} plugin${plugins === 1 ? "" : "s"})`;
        } else if (msg.type === "project" && msg.project) {
          const validated = P.migrate(msg.project);
          edit((p) => Object.assign(p, validated));
          selectedClip = project().clips[0]?.id || null;
          render();
          status(
            `Synced shared session from ${msg.fromName || "collaborator"} in room "${msg.room || room}".`,
          );
        } else if (msg.type === "sync" && Number.isInteger(msg.bpm)) {
          if (msg.bpm >= 70 && msg.bpm <= 180 && msg.bpm !== project().bpm) {
            edit((p) => {
              p.bpm = msg.bpm;
            });
            status(`DAW sync updated tempo to ${msg.bpm} BPM.`);
          }
        } else if (msg.type === "voice") {
          if (Number.isFinite(msg.cutoff)) voiceParams.cutoff = msg.cutoff;
          if (Number.isFinite(msg.resonance)) voiceParams.resonance = msg.resonance;
          if (Number.isFinite(msg.attack)) voiceParams.attack = msg.attack;
          if (Number.isFinite(msg.release)) voiceParams.release = msg.release;
          updateVoiceReadouts();
        }
      } catch {
        // Ignore malformed bridge frames.
      }
    };
    ws.onerror = () => {
      status("Could not connect to Jam Room / native bridge at /v2/bridge.");
    };
    ws.onclose = () => {
      if (bridgeSocket === ws) {
        bridgeSocket = null;
        bridgeConnected = false;
        $("bridge-status").textContent = "Disconnected";
        $("bridge-connect").textContent = "Join Jam Room";
        $("bridge-connect").setAttribute("aria-pressed", "false");
        $("bridge-sync").disabled = true;
        if ($("bridge-share-project")) $("bridge-share-project").disabled = true;
      }
    };
  } catch {
    bridgeSocket = null;
    status("Could not open Jam Room connection.");
  }
}
function connectTrackEq(ctx, sourceNode, eq, destination) {
  if (!eq || (!eq.low && !eq.mid && !eq.high) || !ctx.createBiquadFilter) {
    sourceNode.connect(destination);
    return [];
  }
  const low = ctx.createBiquadFilter();
  low.type = "lowshelf";
  low.frequency.value = 220;
  low.gain.value = eq.low || 0;
  const mid = ctx.createBiquadFilter();
  mid.type = "peaking";
  mid.frequency.value = 1200;
  mid.Q.value = 1;
  mid.gain.value = eq.mid || 0;
  const high = ctx.createBiquadFilter();
  high.type = "highshelf";
  high.frequency.value = 4500;
  high.gain.value = eq.high || 0;
  sourceNode.connect(low);
  low.connect(mid);
  mid.connect(high);
  high.connect(destination);
  return [low, mid, high];
}
function triggerInstrument(ctx, destination, t, n, time, duration) {
  const freq = 440 * 2 ** ((n.pitch - 69) / 12);
  const end = time + Math.max(0.02, duration);
  const peak = ((t.volume * n.velocity) / 127) * 0.25;
  const pan = ctx.createStereoPanner();
  pan.pan.value = t.pan;
  const eqNodes = connectTrackEq(ctx, pan, t.eq, destination);
  const cleanup = (nodes) => {
    nodes.forEach((node) => node?.disconnect?.());
    pan.disconnect();
    eqNodes.forEach((node) => node?.disconnect?.());
  };

  if (t.wave === "sampler" && trackSamples.has(t.id) && ctx.createBufferSource) {
    const src = ctx.createBufferSource();
    const g = ctx.createGain();
    src.buffer = trackSamples.get(t.id);
    if (src.playbackRate) src.playbackRate.value = 2 ** ((n.pitch - 60) / 12);
    g.gain.setValueAtTime(peak * 2.2, time);
    g.gain.linearRampToValueAtTime(0, end + 0.08);
    src.connect(g);
    g.connect(pan);
    src.start(time);
    src.stop(end + 0.09);
    if (ctx === audio) voices.add(src);
    src.onended = () => {
      voices.delete(src);
      cleanup([src, g]);
    };
    return;
  }

  if (["piano", "rhodes", "bass808", "guitar"].includes(t.wave)) {
    const g = ctx.createGain();
    const filter = ctx.createBiquadFilter?.();
    const osc1 = ctx.createOscillator();
    const osc2 = ctx.createOscillator();
    if (t.wave === "piano") {
      osc1.type = "triangle";
      osc2.type = "sine";
      osc1.frequency.value = freq;
      osc2.frequency.value = freq * 2;
      g.gain.setValueAtTime(0, time);
      g.gain.linearRampToValueAtTime(peak * 1.3, time + 0.004);
      g.gain.linearRampToValueAtTime(peak * 0.45, time + Math.min(0.18, duration));
      g.gain.linearRampToValueAtTime(0, end + 0.06);
      if (filter) {
        filter.type = "lowpass";
        filter.frequency.value = Math.min(voiceParams.cutoff, 3800);
      }
    } else if (t.wave === "rhodes") {
      osc1.type = "sine";
      osc2.type = "sine";
      osc1.frequency.value = freq;
      osc2.frequency.value = freq * 4;
      g.gain.setValueAtTime(0, time);
      g.gain.linearRampToValueAtTime(peak * 1.15, time + 0.006);
      g.gain.linearRampToValueAtTime(peak * 0.55, time + Math.min(0.14, duration));
      g.gain.linearRampToValueAtTime(0, end + 0.12);
      if (filter) {
        filter.type = "lowpass";
        filter.frequency.value = Math.min(voiceParams.cutoff, 2800);
      }
    } else if (t.wave === "bass808") {
      osc1.type = "sine";
      osc2.type = "triangle";
      if (osc1.frequency.setValueAtTime && osc1.frequency.exponentialRampToValueAtTime) {
        osc1.frequency.setValueAtTime(Math.min(400, freq * 2.1), time);
        osc1.frequency.exponentialRampToValueAtTime(Math.max(24, freq), time + 0.045);
      } else {
        osc1.frequency.value = freq;
      }
      osc2.frequency.value = freq;
      g.gain.setValueAtTime(0, time);
      g.gain.linearRampToValueAtTime(peak * 1.5, time + 0.005);
      g.gain.linearRampToValueAtTime(0, end + 0.08);
      if (filter) {
        filter.type = "lowpass";
        filter.frequency.value = Math.min(voiceParams.cutoff, 900);
      }
    } else {
      osc1.type = "sawtooth";
      osc2.type = "triangle";
      osc1.frequency.value = freq;
      osc2.frequency.value = freq * 1.003;
      g.gain.setValueAtTime(0, time);
      g.gain.linearRampToValueAtTime(peak * 1.1, time + 0.003);
      g.gain.linearRampToValueAtTime(0, end + 0.05);
      if (filter) {
        filter.type = "lowpass";
        if (filter.frequency.setValueAtTime && filter.frequency.exponentialRampToValueAtTime) {
          filter.frequency.setValueAtTime(Math.min(voiceParams.cutoff, 4200), time);
          filter.frequency.exponentialRampToValueAtTime(520, end);
        } else {
          filter.frequency.value = 1800;
        }
      }
    }
    const g2 = ctx.createGain();
    g2.gain.value = t.wave === "rhodes" ? 0.14 : 0.3;
    if (filter) {
      osc1.connect(filter);
      osc2.connect(g2);
      g2.connect(filter);
      filter.connect(g);
    } else {
      osc1.connect(g);
      osc2.connect(g2);
      g2.connect(g);
    }
    g.connect(pan);
    osc1.start(time);
    osc2.start(time);
    osc1.stop(end + 0.12);
    osc2.stop(end + 0.12);
    if (ctx === audio) {
      voices.add(osc1);
      voices.add(osc2);
    }
    osc1.onended = () => {
      voices.delete(osc1);
      voices.delete(osc2);
      cleanup([osc1, osc2, g2, filter, g]);
    };
    return;
  }

  const osc = ctx.createOscillator(),
    filter = ctx.createBiquadFilter?.(),
    gain = ctx.createGain(),
    attack = Math.min(voiceParams.attack, Math.max(0.005, duration * 0.4)),
    release = Math.min(voiceParams.release, Math.max(0.015, duration * 0.5));
  osc.type = ["sine", "triangle", "sawtooth", "square"].includes(t.wave)
    ? t.wave
    : "sine";
  osc.frequency.value = freq;
  gain.gain.setValueAtTime(0, time);
  gain.gain.linearRampToValueAtTime(peak, time + attack);
  gain.gain.setValueAtTime(peak * 0.8, Math.max(time + attack, end - release));
  gain.gain.linearRampToValueAtTime(0, end);
  if (filter) {
    filter.type = "lowpass";
    filter.frequency.value = voiceParams.cutoff;
    filter.Q.value = voiceParams.resonance;
    osc.connect(filter);
    filter.connect(gain);
  } else {
    osc.connect(gain);
  }
  gain.connect(pan);
  osc.start(time);
  osc.stop(end);
  if (ctx === audio) voices.add(osc);
  osc.onended = () => {
    voices.delete(osc);
    cleanup([osc, filter, gain]);
  };
}
function voice(t, n, time, duration) {
  if (!t.volume) return;
  sendMidiNote(t, n, time, duration);
  if (bridgeConnected) {
    const ch = trackChannel(t.id) & 15;
    const vel = Math.max(1, Math.min(127, Math.round(n.velocity * t.volume)));
    sendBridge({
      type: "midi",
      bytes: [0x90 | ch, n.pitch & 127, vel],
      channel: ch,
      trackId: t.id,
      durationMs: Math.round(duration * 1000),
    });
  }
  if (t.role === "drums") {
    triggerDrum(audio, master, n.pitch, n.velocity, t.volume, t.pan, time);
    return;
  }
  triggerInstrument(audio, master, t, n, time, duration);
}
async function previewPitch(pitch) {
  try {
    ensureAudio();
    await audio.resume();
    voice(
      project().tracks.find((t) => t.id === clip()?.trackId) ||
        project().tracks[0],
      { pitch, velocity: 90 },
      audio.currentTime,
      0.2,
    );
  } catch (e) {
    status(e.message);
  }
}
function events() {
  const p = project(),
    solo = p.tracks.some((t) => t.solo);
  return p.clips.flatMap((c) => {
    const t = p.tracks.find((t) => t.id === c.trackId);
    if (t.muted || (solo && !t.solo)) return [];
    return (
      audition && candidate?.sourceClipId === c.id
        ? candidate.clip.notes
        : c.notes
    ).map((n) => ({ track: t, note: n, tick: c.startTick + n.startTick }));
  });
}
function schedule() {
  if (!playing) return;
  const p = project(),
    seconds = 60 / p.bpm / 480,
    span = p.loop.endTick - p.loop.startTick;
  const now = Math.max(0, (audio.currentTime - anchor) / seconds),
    until = now + 0.1 / seconds,
    from = Math.max(scheduledUntil, now),
    notes = events();
  for (
    let cycle = Math.floor(from / span);
    cycle <= Math.floor(until / span);
    cycle++
  )
    for (const e of notes) {
      if (e.tick < p.loop.startTick || e.tick >= p.loop.endTick) continue;
      const tick = cycle * span + e.tick - p.loop.startTick;
      if (tick >= from && tick < until)
        voice(
          e.track,
          e.note,
          anchor + tick * seconds,
          Math.min(e.note.durationTicks, p.loop.endTick - e.tick) * seconds,
        );
    }
  if (metronomeEnabled) {
    const firstBeat = Math.ceil(from / P.PPQ) * P.PPQ;
    for (let beat = firstBeat; beat < until; beat += P.PPQ) {
      const songTick = p.loop.startTick + (beat % span);
      playClick(anchor + beat * seconds, songTick % P.BAR === 0);
    }
  }
  scheduledUntil = until;
  timer = setTimeout(schedule, 25);
}
function animate() {
  if (!playing) return;
  const p = project(),
    cursor =
      p.loop.startTick +
      (Math.max(0, (audio.currentTime - anchor) * p.bpm * 8) %
        (p.loop.endTick - p.loop.startTick));
  $("position").textContent =
    `${Math.floor(cursor / P.BAR) + 1}.${Math.floor((cursor % P.BAR) / 480) + 1}.${Math.floor((cursor % 480) / 120) + 1}`;
  $("playhead").style.left =
    `calc(240px + (100% - 240px) * ${cursor / p.lengthTicks})`;
  updateMeter();
  frame = requestAnimationFrame(animate);
}
function drawVisualizer(waveData, spectrumData) {
  const canvas = $("visualizer");
  if (!canvas || typeof canvas.getContext !== "function") return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const w = canvas.width || 136,
    h = canvas.height || 28;
  ctx.clearRect(0, 0, w, h);
  ctx.strokeStyle = "#2b3035";
  ctx.beginPath();
  ctx.moveTo(0, h / 2);
  ctx.lineTo(w, h / 2);
  ctx.stroke();
  if (spectrumData && visualizerMode !== "wave") {
    const bars = 24;
    const binStep = Math.max(1, Math.floor(spectrumData.length / bars));
    const barW = w / bars;
    ctx.fillStyle = "rgba(84, 203, 177, 0.32)";
    for (let i = 0; i < bars; i++) {
      const mag = spectrumData[i * binStep] / 255;
      const bh = mag * (h - 2);
      ctx.fillRect(i * barW + 1, h - bh, Math.max(1, barW - 2), bh);
    }
  }
  if (waveData && visualizerMode !== "spectrum") {
    ctx.strokeStyle = "#54cbb1";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    const step = w / waveData.length;
    for (let i = 0; i < waveData.length; i++) {
      const x = i * step;
      const y = h / 2 - waveData[i] * (h * 0.44);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }
}
function updateMeter() {
  analyser.getFloatTimeDomainData(samples);
  if (freqBins && analyser.getByteFrequencyData)
    analyser.getByteFrequencyData(freqBins);
  const peak = samples.reduce((m, v) => Math.max(m, Math.abs(v)), 0);
  $("meter").value = Math.min(1, peak);
  $("level").textContent = peak
    ? `${(20 * Math.log10(peak)).toFixed(1)} dBFS`
    : "Silence";
  drawVisualizer(samples, freqBins);
}
async function start() {
  if (playing || starting) {
    stop();
    return;
  }
  starting = true;
  const token = ++generation;
  try {
    ensureAudio();
    await audio.resume();
    if (token !== generation) return;
    starting = false;
    playing = true;
    anchor = audio.currentTime + 0.05;
    scheduledUntil = 0;
    sendMidiControls();
    sendBridgeSync("play", project().loop.startTick);
    const p = project();
    const secondsPerTick = 60 / p.bpm / P.PPQ;
    (p.audioRegions || []).forEach((r) => {
      if (r.muted || !r.volume) return;
      const buf = audioBuffers.get(r.id);
      if (!buf || r.startTick < p.loop.startTick || r.startTick >= p.loop.endTick)
        return;
      const src = audio.createBufferSource();
      const gain = audio.createGain();
      src.buffer = buf;
      gain.gain.value = r.volume;
      src.connect(gain);
      gain.connect(master);
      const when = anchor + (r.startTick - p.loop.startTick) * secondsPerTick;
      const dur = Math.min(
        r.trimEndSec - r.trimStartSec,
        (p.loop.endTick - r.startTick) * secondsPerTick,
      );
      if (dur > 0) {
        src.start(when, r.trimStartSec, dur);
        voices.add(src);
        src.onended = () => {
          voices.delete(src);
          src.disconnect();
          gain.disconnect();
        };
      }
    });
    $("play").textContent = "Stop";
    schedule();
    animate();
  } catch (e) {
    stop();
    status("Audio could not start.");
  }
}
function stop() {
  generation++;
  starting = false;
  playing = false;
  clearTimeout(timer);
  cancelAnimationFrame(frame);
  voices.forEach((v) => v.stop());
  voices.clear();
  allMidiNotesOff();
  sendBridgeSync("stop", 0);
  $("play").textContent = "Play";
  $("position").textContent = "1.1.1";
  $("playhead").style.left = "240px";
  $("meter").value = 0;
  $("level").textContent = "Silence";
  drawVisualizer(null, null);
}
function download(bytes, name, type) {
  const url = URL.createObjectURL(new Blob([bytes], { type })),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$("play").onclick = start;
$("metronome").onclick = () => {
  metronomeEnabled = !metronomeEnabled;
  $("metronome").setAttribute("aria-pressed", String(metronomeEnabled));
  status(metronomeEnabled ? "Metronome click enabled." : "Metronome click off.");
};
$("qwerty-keys").onclick = () => {
  qwertyEnabled = !qwertyEnabled;
  $("qwerty-keys").setAttribute("aria-pressed", String(qwertyEnabled));
  status(
    qwertyEnabled
      ? "QWERTY musical keyboard on (A-K plays C4-C5; hold Shift to record into clip)."
      : "QWERTY musical keyboard off.",
  );
};
$("master-volume").oninput = $("master-volume").onchange = () => {
  masterVolume = Math.max(0, Math.min(1, Number($("master-volume").value) / 100));
  if (master) master.gain.value = masterVolume;
};
$("add-track").onclick = () => {
  const role = $("new-track-role")?.value || "lead";
  let createdClipId = null;
  edit((p) => {
    const { clip: created } = P.addTrack(p, role);
    createdClipId = created.id;
  });
  if (createdClipId && project().clips.some((c) => c.id === createdClipId)) {
    selectedClip = createdClipId;
    selectedNote = null;
    selectedNotes.clear();
    render();
    status(`Added ${role} track. Undo removes it.`);
  }
};
$("undo").onclick = () => {
  stop();
  audition = false;
  history.undo();
  render();
};
$("redo").onclick = () => {
  stop();
  audition = false;
  history.redo();
  render();
};
$("project-name").onchange = () =>
  edit((p) => {
    p.name = $("project-name").value;
  });
$("bpm").onchange = () =>
  edit((p) => {
    p.bpm = Number($("bpm").value);
  });
for (const key of ["tonic", "scale"])
  $(key).onchange = () =>
    edit((p) => {
      p.key[key] = $(key).value;
    });
$("style").onchange = () =>
  edit((p) => {
    p.style = $("style").value;
  });
$("loop").onchange = () =>
  edit((p) => {
    const mode = $("loop").value;
    p.loop = {
      startTick: 0,
      endTick:
        mode === "bar"
          ? P.BAR
          : mode === "2bars"
            ? 2 * P.BAR
            : mode === "4bars"
              ? 4 * P.BAR
              : p.lengthTicks,
    };
  });
$("save").onclick = () => {
  try {
    localStorage.setItem(v2Key, JSON.stringify(project()));
    status("Session saved.");
  } catch (e) {
    status("Could not save: browser storage unavailable.");
  }
};
function loadData(data) {
  const next = P.migrate(data);
  aiLocks.clear();
  stop();
  history = new P.History(next);
  selectedClip = next.clips[0]?.id;
  selectedNote = null;
  candidate = null;
  selectedNotes.clear();
  audition = false;
  render();
  restorePersistedAudioBuffers();
}
$("load").onclick = () => {
  try {
    const saved = localStorage.getItem(v2Key) || localStorage.getItem(v1Key);
    if (!saved) throw new Error("No saved session.");
    loadData(JSON.parse(saved));
    status("Session loaded. Legacy save preserved.");
  } catch (e) {
    status(e.message);
  }
};
function exportTrackStem(trackId) {
  try {
    const stem = P.midiStems(project()).find((s) => s.trackId === trackId);
    if (!stem) throw new Error("Track not found.");
    download(stem.bytes, stem.filename, "audio/midi");
    status(`Exported MIDI stem: ${stem.filename}.`);
  } catch (e) {
    status(e.message);
  }
}
function loadPreset(presetId) {
  const preset = P.patternLibrary.find((item) => item.id === presetId);
  if (!preset) {
    status("Unknown pattern preset.");
    return;
  }
  aiLocks.clear();
  candidate = null;
  sourceRequest = null;
  selectedNote = null;
  selectedNotes.clear();
  edit((p) => P.applyPreset(p, presetId));
  selectedClip = project().clips[0]?.id || null;
  render();
  status(`Loaded preset: ${preset.name}. Undo restores previous session.`);
}
$("export-midi").onclick = () => {
  try {
    download(P.midi(project()), "session.mid", "audio/midi");
    status("All tracks exported as MIDI.");
  } catch (e) {
    status(e.message);
  }
};
$("export-stems").onclick = () => {
  try {
    const stems = P.midiStems(project());
    stems.forEach((stem) => download(stem.bytes, stem.filename, "audio/midi"));
    status(`Exported ${stems.length} individual MIDI stems.`);
  } catch (e) {
    status(e.message);
  }
};
$("export-wav").onclick = exportWavMix;
$("export-wav-stems").onclick = exportWavStems;
$("record-mic").onclick = toggleRecording;
$("import-audio").onchange = async (e) => {
  try {
    const file = e.target.files[0];
    if (!file) return;
    ensureAudio();
    const decoded = await audio.decodeAudioData(await file.arrayBuffer());
    const name = file.name.replace(/\.[^.]+$/, "") || "Imported Audio";
    addAudioRegionFromBuffer(name, decoded, 0);
  } catch {
    status("Could not import audio file.");
  } finally {
    e.target.value = "";
  }
};
$("midi-connect").onclick = connectMidi;
$("midi-output").onchange = () => {
  midiOutputId = $("midi-output").value;
  const out = activeMidiOutput();
  status(out ? `MIDI output: ${out.name || out.id}.` : "MIDI output disabled.");
};
$("load-preset").onclick = () => loadPreset($("preset-select").value);
$("bridge-connect").onclick = toggleBridge;
$("bridge-share-project").onclick = () => {
  if (sendBridge({ type: "project", project: project() })) {
    const room = $("bridge-room")?.value?.trim?.() || "default";
    status(`Shared current session to Jam Room "${room}".`);
  }
};
$("bridge-sync").onclick = () => {
  if (sendBridgeSync(playing ? "play" : "stop", project().loop.startTick))
    status(`Sent DAW sync pulse (${project().bpm} BPM).`);
};
for (const [el, key] of [
  ["voice-cutoff", "cutoff"],
  ["voice-resonance", "resonance"],
  ["voice-attack", "attack"],
  ["voice-release", "release"],
]) {
  $(el).oninput = $(el).onchange = () => {
    voiceParams[key] = Number($(el).value);
    updateVoiceReadouts();
    sendBridgeVoice();
  };
}
$("export-project").onclick = () =>
  download(
    JSON.stringify(project(), null, 2),
    "session.json",
    "application/json",
  );
$("import-project").onchange = async (e) => {
  try {
    const file = e.target.files[0];
    if (!file) return;
    if (file.size > 2097152) throw new Error("Project exceeds 2 MiB.");
    loadData(JSON.parse(await file.text()));
    status("Project imported.");
  } catch (e) {
    status(e.message);
  } finally {
    e.target.value = "";
  }
};
$("clip-start").onchange = () => {
  const c = clip();
  if (c)
    edit((p) => {
      p.clips.find((x) => x.id === c.id).startTick =
        (Number($("clip-start").value) - 1) * P.BAR;
    });
};
$("clip-length").onchange = () => {
  const c = clip();
  if (c)
    edit((p) => {
      p.clips.find((x) => x.id === c.id).lengthTicks =
        Number($("clip-length").value) * P.BAR;
    });
};
$("duplicate").onclick = () => {
  const c = clip();
  if (c)
    edit((p) => {
      const next = P.copy(c);
      next.id = P.id();
      next.startTick += c.lengthTicks;
      next.notes.forEach((n) => {
        n.id = P.id();
      });
      p.clips.push(next);
    });
};
$("delete-clip").onclick = () => {
  const c = clip();
  if (c) {
    aiLocks.delete(c.id);
    if (candidate?.sourceClipId === c.id) {
      candidate = null;
      sourceRequest = null;
    }
    selectedNote = null;
    selectedNotes.clear();
    edit((p) => {
      p.clips = p.clips.filter((x) => x.id !== c.id);
    });
  }
};
for (const [el, key] of [
  ["note-pitch", "pitch"],
  ["note-start", "startTick"],
  ["note-duration", "durationTicks"],
  ["note-velocity", "velocity"],
])
  $(el).onchange = () => {
    const c = clip();
    if (c)
      edit((p) => {
        p.clips
          .find((x) => x.id === c.id)
          .notes.find((n) => n.id === selectedNote)[key] = Number($(el).value);
      });
  };
$("delete-note").onclick = () => {
  const c = clip();
  const ids = selectionIds();
  if (c)
    edit((p) => {
      const target = p.clips.find((x) => x.id === c.id);
      target.notes = target.notes.filter((n) => !ids.has(n.id));
    });
};
$("add-note").onclick = () => {
  const c = clip();
  if (!c) return;
  const pitch = project().tracks.find((t) => t.id === c.trackId).pitch;
  let start = 0;
  while (
    start < c.lengthTicks &&
    c.notes.some(
      (n) =>
        n.pitch === pitch &&
        n.startTick < start + 120 &&
        start < n.startTick + n.durationTicks,
    )
  )
    start += 120;
  if (start >= c.lengthTicks) {
    status("No free space for another note at this pitch.");
    return;
  }
  const id = P.id();
  edit((p) =>
    p.clips
      .find((x) => x.id === c.id)
      .notes.push({
        id,
        pitch,
        startTick: start,
        durationTicks: Math.min(120, c.lengthTicks - start),
        velocity: 100,
      }),
  );
  selectNote(id);
  render();
};
$("select-all").onclick = () => {
  selectedNotes.clear();
  clip()?.notes.forEach((n) => selectedNotes.add(n.id));
  selectedNote = [...selectedNotes][0] || null;
  render();
};
$("duplicate-notes").onclick = () => {
  const c = clip(),
    ids = selectionIds();
  if (!c || !ids.size) return;
  const notes = c.notes.filter((n) => ids.has(n.id));
  const start = Math.min(...notes.map((n) => n.startTick));
  const end = Math.max(...notes.map((n) => n.startTick + n.durationTicks));
  const offset = Math.ceil((end - start) / 120) * 120;
  const copies = notes.map((n) => ({
    ...n,
    id: P.id(),
    startTick: n.startTick + offset,
  }));
  edit((p) => p.clips.find((x) => x.id === c.id).notes.push(...copies));
  if (copies.every((n) => clip()?.notes.some((x) => x.id === n.id))) {
    selectedNotes.clear();
    copies.forEach((n) => selectedNotes.add(n.id));
    selectedNote = copies[0].id;
    render();
  }
};
$("connect").onclick = connect;
$("lock-note").onchange = () => {
  if (!clip()?.notes.some((n) => n.id === selectedNote) || audition) return;
  stop();
  const locks = aiLocks.get(selectedClip) || new Set();
  if ($("lock-note").checked) locks.add(selectedNote);
  else locks.delete(selectedNote);
  aiLocks.set(selectedClip, locks);
  render();
  status(locks.has(selectedNote) ? "Note protected." : "Note unprotected.");
};
$("clear-locks").onclick = () => {
  stop();
  aiLocks.delete(selectedClip);
  render();
  status("Clip locks cleared.");
};
$("import-midi").onchange = async (e) => {
  try {
    const file = e.target.files[0];
    if (!file) return;
    if (file.size > 1048576) throw new Error("MIDI file exceeds 1 MiB.");
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binary = "";
    for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
    const dataBase64 = btoa(binary);
    status(`Importing MIDI: ${file.name}...`);
    const ingested = await jsonFetch("/v2/ingest-midi", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filename: file.name,
        dataBase64,
        style: project().style,
      }),
    });
    aiLocks.clear();
    candidate = null;
    sourceRequest = null;
    takes = [];
    selectedNote = null;
    selectedNotes.clear();
    edit((p) => P.applyImportedMidi(p, ingested));
    selectedClip = project().clips[0]?.id || null;
    render();
    status(`Imported ${ingested.clips.length} MIDI track(s) from ${file.name}.`);
  } catch (err) {
    status(err.message);
  } finally {
    e.target.value = "";
  }
};
$("compose-song").onclick = composeSong;
$("compose-audio").onclick = composeAudioStem;
$("load-sample").onchange = async (e) => {
  try {
    const file = e.target.files[0];
    if (!file) return;
    const t = selectedTrack();
    if (!t) return;
    ensureAudio();
    const decoded = await audio.decodeAudioData(await file.arrayBuffer());
    trackSamples.set(t.id, decoded);
    edit((p) => {
      const target = p.tracks.find((x) => x.id === t.id);
      if (target) target.wave = "sampler";
    });
    status(`Loaded one-shot sample "${file.name}" onto ${t.name} (Custom Sampler).`);
  } catch {
    status("Could not decode custom sample file.");
  } finally {
    e.target.value = "";
  }
};
for (const band of ["low", "mid", "high"]) {
  $(`eq-${band}`).oninput = $(`eq-${band}`).onchange = () => {
    const t = selectedTrack();
    if (!t) return;
    const val = Number($(`eq-${band}`).value);
    edit((p) => {
      const target = p.tracks.find((x) => x.id === t.id);
      if (target) {
        target.eq = { low: 0, mid: 0, high: 0, ...(target.eq || {}) };
        target.eq[band] = val;
      }
    });
  };
}
$("master-limiter").onclick = () => {
  limiterEnabled = !limiterEnabled;
  if (limiterNode) {
    limiterNode.threshold.value = limiterEnabled ? limiterThreshold : 0;
    limiterNode.ratio.value = limiterEnabled ? 12 : 1;
  }
  syncTrackEqControls();
  status(
    limiterEnabled
      ? `Master bus limiter enabled (${limiterThreshold} dB).`
      : "Master bus limiter bypassed.",
  );
};
$("limiter-threshold").oninput = $("limiter-threshold").onchange = () => {
  limiterThreshold = Number($("limiter-threshold").value);
  if (limiterNode && limiterEnabled) limiterNode.threshold.value = limiterThreshold;
  syncTrackEqControls();
};
$("fx-reverb").oninput = $("fx-reverb").onchange = () => {
  fxParams.reverb = Number($("fx-reverb").value) / 100;
  updateFxControls();
};
$("fx-delay").oninput = $("fx-delay").onchange = () => {
  fxParams.delay = Number($("fx-delay").value) / 100;
  updateFxControls();
};
$("release-title").oninput = $("release-artist").oninput = syncReleaseArtwork;
$("release-cover-input").onchange = (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const url = URL.createObjectURL(file);
  if ($("release-art")) $("release-art").style.backgroundImage = `url("${url}")`;
  status(`Updated release cover art: ${file.name}.`);
};
$("render-release").onclick = renderReleasePreview;
$("export-release").onclick = exportReleasePack;
const uiStrings = {
  en: {
    play: "Play",
    stop: "Stop",
    save: "Save",
    load: "Load",
    undo: "Undo",
    redo: "Redo",
    tabPiano: "Piano Roll",
    tabAi: "AI Studio",
    tabBridge: "Synth, FX & Bridge",
    tabRelease: "Release & Platforms",
    composeSong: "Compose Full Song",
    composeAudio: "Render AI Audio Stem",
    promptPlaceholder:
      "Describe a song in any language (K-Pop, City Pop, Mandopop, Reggaeton, Afrobeats, Lo-Fi...)",
  },
  ko: {
    play: "재생",
    stop: "정지",
    save: "저장",
    load: "불러오기",
    undo: "실행 취소",
    redo: "다시 실행",
    tabPiano: "피아노 롤",
    tabAi: "AI 스튜디오",
    tabBridge: "신스 · FX · 잼룸",
    tabRelease: "발매 · 글로벌 플랫폼",
    composeSong: "AI 전체 곡 생성",
    composeAudio: "AI 오디오 스템 렌더",
    promptPlaceholder:
      "원하는 곡을 입력하세요 (예: 멜론 스타일 122 BPM 케이팝, 몽환적인 로파이 비트...)",
  },
  zh: {
    play: "播放",
    stop: "停止",
    save: "保存",
    load: "加载",
    undo: "撤销",
    redo: "重做",
    tabPiano: "钢琴卷帘",
    tabAi: "AI 创作室",
    tabBridge: "合成器 · 效果 · 协作房",
    tabRelease: "发行 · 全球音乐平台",
    composeSong: "AI 生成完整歌曲",
    composeAudio: "渲染 AI 音频分轨",
    promptPlaceholder:
      "描述你想创作的歌曲 (例如: QQ音乐风格 88 BPM 华语抒情流行, 电子舞曲...)",
  },
  ja: {
    play: "再生",
    stop: "停止",
    save: "保存",
    load: "読み込み",
    undo: "元に戻す",
    redo: "やり直す",
    tabPiano: "ピアノロール",
    tabAi: "AI スタジオ",
    tabBridge: "シンセ · FX · ジャムルーム",
    tabRelease: "リリース · 音楽プラットフォーム",
    composeSong: "AI フル曲を生成",
    composeAudio: "AI オーディオステム生成",
    promptPlaceholder:
      "曲のイメージを入力 (例: 114 BPM シティポップ, 夜のローファイビート...)",
  },
  es: {
    play: "Reproducir",
    stop: "Detener",
    save: "Guardar",
    load: "Cargar",
    undo: "Deshacer",
    redo: "Rehacer",
    tabPiano: "Piano Roll",
    tabAi: "Estudio IA",
    tabBridge: "Sinte · FX · Sala Jam",
    tabRelease: "Lanzamiento y Plataformas",
    composeSong: "Componer Canción IA",
    composeAudio: "Renderizar Stem IA",
    promptPlaceholder:
      "Describe tu canción (ej. reggaeton dembow 96 bpm en La menor, afrobeats...)",
  },
};
function applyLanguage(lang) {
  const dict = uiStrings[lang] || uiStrings.en;
  if (document.documentElement) document.documentElement.lang = lang;
  if ($("play")) $("play").textContent = playing ? dict.stop : dict.play;
  if ($("save")) $("save").textContent = dict.save;
  if ($("load")) $("load").textContent = dict.load;
  if ($("undo")) $("undo").textContent = dict.undo;
  if ($("redo")) $("redo").textContent = dict.redo;
  if ($("tab-piano")) $("tab-piano").textContent = dict.tabPiano;
  if ($("tab-ai")) $("tab-ai").textContent = dict.tabAi;
  if ($("tab-bridge")) $("tab-bridge").textContent = dict.tabBridge;
  if ($("tab-release")) $("tab-release").textContent = dict.tabRelease;
  if ($("compose-song")) $("compose-song").textContent = dict.composeSong;
  if ($("compose-audio")) $("compose-audio").textContent = dict.composeAudio;
  if ($("ai-prompt")) $("ai-prompt").placeholder = dict.promptPlaceholder;
}
$("ui-lang").onchange = () => {
  const lang = $("ui-lang").value;
  applyLanguage(lang);
  status(`Language switched to ${lang.toUpperCase()}.`);
};
$("platform-source").onchange = () => {
  const src = $("platform-source").value;
  if ($("platform-country")) {
    if (src === "melon") $("platform-country").value = "KR";
    else if (src === "qq-music") $("platform-country").value = "TW";
    else if (src === "line-music") $("platform-country").value = "JP";
  }
};
$("platform-search-btn").onclick = searchPlatforms;
$("platform-search-input").onkeydown = (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    searchPlatforms();
  }
};
$("generate").onclick = () => generate();
$("generate-takes").onclick = () => generateTakes(3);
$("audition").onclick = () => {
  try {
    if (JSON.stringify(sourceRequest) !== JSON.stringify(currentRequest()))
      throw new Error("This preview is stale. Generate again.");
    stop();
    audition = !audition;
    render();
    start();
  } catch (e) {
    status(e.message);
  }
};
$("reject").onclick = () => {
  stop();
  candidate = null;
  sourceRequest = null;
  takes = [];
  activeTakeIndex = 0;
  audition = false;
  render();
  status("Variation discarded.");
};
$("accept").onclick = () => {
  try {
    stop();
    P.accept(history, candidate, sourceRequest, currentRequest());
    candidate = null;
    sourceRequest = null;
    takes = [];
    activeTakeIndex = 0;
    audition = false;
    render();
    status("Variation accepted. Undo restores the original.");
  } catch (e) {
    status(e.message);
  }
};
function nudgeSelectedNotes(deltaTicks, deltaPitch) {
  const c = clip(),
    ids = selectionIds();
  if (!c || !ids.size || audition) return;
  const originals = c.notes.filter((n) => ids.has(n.id));
  const moved = P.moveNotes(originals, c.lengthTicks, deltaTicks, deltaPitch);
  edit((p) => {
    const target = p.clips.find((x) => x.id === c.id);
    moved.forEach((note) =>
      Object.assign(
        target.notes.find((x) => x.id === note.id),
        note,
      ),
    );
  });
}
function handleKeydown(e) {
  if (activeDrag) return;
  if (["INPUT", "SELECT", "TEXTAREA"].includes(e.target?.tagName)) return;
  const mod = Boolean(e.metaKey || e.ctrlKey);
  const key = (e.key || "").toLowerCase();
  if (qwertyEnabled && !mod && Object.prototype.hasOwnProperty.call(qwertyMap, key)) {
    e.preventDefault();
    const pitch = qwertyMap[key];
    previewPitch(pitch);
    const c = clip();
    if (c && (playing || e.shiftKey) && !audition) {
      let start = 0;
      if (playing && audio) {
        const p = project();
        const cursor =
          p.loop.startTick +
          (Math.max(0, (audio.currentTime - anchor) * p.bpm * 8) %
            (p.loop.endTick - p.loop.startTick));
        start = Math.round((cursor - c.startTick) / 120) * 120;
      } else {
        while (
          start < c.lengthTicks &&
          c.notes.some(
            (n) =>
              n.pitch === pitch &&
              n.startTick < start + 120 &&
              start < n.startTick + n.durationTicks,
          )
        )
          start += 120;
      }
      if (start >= 0 && start < c.lengthTicks) {
        const id = P.id();
        edit((p) =>
          p.clips
            .find((x) => x.id === c.id)
            .notes.push({
              id,
              pitch,
              startTick: start,
              durationTicks: Math.min(120, c.lengthTicks - start),
              velocity: 100,
            }),
        );
        if (clip()?.notes.some((n) => n.id === id)) {
          selectNote(id);
          render();
        }
      }
    }
    return;
  }
  if (e.code === "Space") {
    e.preventDefault();
    start();
    return;
  }
  if (mod && key === "z") {
    e.preventDefault();
    stop();
    audition = false;
    e.shiftKey ? history.redo() : history.undo();
    render();
    return;
  }
  if (mod && key === "y") {
    e.preventDefault();
    stop();
    audition = false;
    history.redo();
    render();
    return;
  }
  if (mod && key === "a") {
    if (!clip()?.notes.length || audition) return;
    e.preventDefault();
    $("select-all").onclick();
    return;
  }
  if (mod && key === "d") {
    if (audition) return;
    e.preventDefault();
    if (selectionIds().size) $("duplicate-notes").onclick();
    else if (clip()) $("duplicate").onclick();
    return;
  }
  if (e.key === "Delete" || e.key === "Backspace") {
    if (!selectionIds().size || audition) return;
    e.preventDefault();
    $("delete-note").onclick();
    return;
  }
  if (e.key === "Escape") {
    if (selectionIds().size) {
      e.preventDefault();
      selectedNotes.clear();
      selectedNote = null;
      render();
    }
    return;
  }
  if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.key)) {
    if (!selectionIds().size || audition) return;
    e.preventDefault();
    const step = e.shiftKey ? 12 : 1;
    if (e.key === "ArrowUp") nudgeSelectedNotes(0, step);
    else if (e.key === "ArrowDown") nudgeSelectedNotes(0, -step);
    else if (e.key === "ArrowRight") nudgeSelectedNotes(120, 0);
    else if (e.key === "ArrowLeft") nudgeSelectedNotes(-120, 0);
  }
}
document.addEventListener("keydown", handleKeydown);
$("preset-select").replaceChildren(
  ...P.patternLibrary.map(
    (preset) =>
      new Option(`${preset.name} (${preset.bpm} BPM · ${preset.style})`, preset.id),
  ),
);
const dockTabs = [
  ["tab-piano", "panel-piano"],
  ["tab-recording", "panel-recording"],
  ["tab-ai", "panel-ai"],
  ["tab-bridge", "panel-bridge"],
  ["tab-release", "panel-release"],
];
function selectDockTab(activePanelId) {
  dockTabs.forEach(([tabId, panelId]) => {
    const active = panelId === activePanelId;
    const tab = $(tabId);
    const panel = $(panelId);
    if (tab) tab.setAttribute("aria-selected", String(active));
    if (panel) panel.hidden = !active;
  });
}
dockTabs.forEach(([tabId, panelId]) => {
  const tab = $(tabId);
  if (tab) tab.onclick = () => selectDockTab(panelId);
});
$("visualizer").onclick = () => {
  visualizerMode =
    visualizerMode === "both"
      ? "spectrum"
      : visualizerMode === "spectrum"
        ? "wave"
        : "both";
  status(`Visualizer mode: ${visualizerMode}.`);
};
function bindPianoMarquee() {
  const piano = $("piano");
  if (!piano) return;
  piano.onpointerdown = (down) => {
    if (down.button !== 0 || activeDrag || audition) return;
    if (!down.target?.className?.includes?.("note-lane")) return;
    const pianoRect = piano.getBoundingClientRect();
    const startX = down.clientX,
      startY = down.clientY;
    let moved = false,
      box = null;
    const onMove = (ev) => {
      const dx = ev.clientX - startX,
        dy = ev.clientY - startY;
      if (!moved && Math.hypot(dx, dy) < 6) return;
      if (!moved) {
        moved = true;
        box = document.createElement("div");
        box.className = "marquee-box";
        piano.append(box);
      }
      const x1 = Math.min(startX, ev.clientX) - pianoRect.left;
      const y1 = Math.min(startY, ev.clientY) - pianoRect.top;
      const w = Math.abs(ev.clientX - startX);
      const h = Math.abs(ev.clientY - startY);
      box.style.left = `${x1}px`;
      box.style.top = `${y1}px`;
      box.style.width = `${w}px`;
      box.style.height = `${h}px`;
    };
    const onUp = (ev) => {
      document.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerup", onUp);
      if (box) box.remove();
      if (!moved) return;
      dragClickUntil = Date.now() + 200;
      const left = Math.min(startX, ev.clientX);
      const right = Math.max(startX, ev.clientX);
      const top = Math.min(startY, ev.clientY);
      const bottom = Math.max(startY, ev.clientY);
      if (!ev.shiftKey) selectedNotes.clear();
      noteElements.forEach((el, id) => {
        const r = el.getBoundingClientRect();
        if (r.right >= left && r.left <= right && r.bottom >= top && r.top <= bottom)
          selectedNotes.add(id);
      });
      selectedNote = [...selectedNotes].at(-1) || null;
      render();
      status(`Selected ${selectedNotes.size} note${selectedNotes.size === 1 ? "" : "s"}.`);
    };
    document.addEventListener("pointermove", onMove);
    document.addEventListener("pointerup", onUp);
  };
}
bindPianoMarquee();
updateVoiceReadouts();
updateFxControls();
render();
connect();
if (globalThis.navigator?.serviceWorker?.register) {
  globalThis.navigator.serviceWorker.register("./sw.js").catch(() => {});
}
