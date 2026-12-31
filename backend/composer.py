"""Suno-style prompt-to-song multi-track composition engine (POST /v2/compose).

Parses a natural-language musical prompt (genre, mood, BPM, key, energy) and
deterministically synthesizes a full 4-track arrangement (Lead, Harmony, Bass,
Drums) with coherent chord progressions, scale-locked melodies, basslines,
GM drum grooves, and suggested synth/FX settings.
"""

import re
import secrets
from random import Random
from typing import Any, Dict, List, Optional, Tuple

from v2_schema import MAX_SEED, PPQ, TICKS_PER_BAR

TONICS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_TO_SHARP = {"DB": "C#", "EB": "D#", "GB": "F#", "AB": "G#", "BB": "A#"}
SCALES = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
}

# Standard GM drum pitches rendered by the Web Audio DSP drum kit.
KICK = 36
SNARE = 38
CLAP = 39
HAT_CLOSED = 42
HAT_OPEN = 46

GENRE_PROFILES: Dict[str, Dict[str, Any]] = {
    "lofi": {
        "keywords": ("lo-fi", "lofi", "chill", "study", "rain", "sleep", "dreamy", "ambient"),
        "style": "ambient",
        "bpm": 84,
        "key": {"tonic": "F", "scale": "minor"},
        "progressions": [[0, 5, 3, 4], [0, 3, 5, 6]],
        "fx": {"reverb": 0.42, "delay": 0.28, "cutoff": 2400},
        "leadWave": "sine",
        "padWave": "triangle",
        "bassWave": "sine",
    },
    "house": {
        "keywords": ("house", "club", "dance", "edm", "techno", "disco", "groove"),
        "style": "beat",
        "bpm": 124,
        "key": {"tonic": "A", "scale": "minor"},
        "progressions": [[0, 5, 6, 4], [0, 3, 6, 4]],
        "fx": {"reverb": 0.22, "delay": 0.24, "cutoff": 5800},
        "leadWave": "sawtooth",
        "padWave": "triangle",
        "bassWave": "sawtooth",
    },
    "trap": {
        "keywords": ("trap", "hip-hop", "hiphop", "rap", "808", "drill", "boom", "bap"),
        "style": "beat",
        "bpm": 140,
        "key": {"tonic": "C", "scale": "minor"},
        "progressions": [[0, 5, 0, 4], [0, 6, 5, 4]],
        "fx": {"reverb": 0.30, "delay": 0.22, "cutoff": 3800},
        "leadWave": "triangle",
        "padWave": "sine",
        "bassWave": "sine",
    },
    "synthwave": {
        "keywords": ("synthwave", "retro", "80s", "cyberpunk", "neon", "outrun", "night"),
        "style": "melodic",
        "bpm": 108,
        "key": {"tonic": "D", "scale": "minor"},
        "progressions": [[0, 5, 2, 6], [0, 3, 5, 4]],
        "fx": {"reverb": 0.40, "delay": 0.35, "cutoff": 4800},
        "leadWave": "sawtooth",
        "padWave": "sawtooth",
        "bassWave": "sawtooth",
    },
    "neosoul": {
        "keywords": ("soul", "rnb", "r&b", "jazz", "smooth", "warm", "velvet"),
        "style": "balanced",
        "bpm": 92,
        "key": {"tonic": "C", "scale": "major"},
        "progressions": [[1, 4, 0, 5], [3, 2, 1, 0]],
        "fx": {"reverb": 0.34, "delay": 0.20, "cutoff": 3600},
        "leadWave": "sine",
        "padWave": "triangle",
        "bassWave": "triangle",
    },
    "pop": {
        "keywords": ("pop", "upbeat", "happy", "bright", "summer", "anthem", "sunny"),
        "style": "melodic",
        "bpm": 116,
        "key": {"tonic": "G", "scale": "major"},
        "progressions": [[0, 4, 5, 3], [0, 5, 3, 4]],
        "fx": {"reverb": 0.25, "delay": 0.22, "cutoff": 6400},
        "leadWave": "triangle",
        "padWave": "sine",
        "bassWave": "sawtooth",
    },
    "kpop": {
        "keywords": ("k-pop", "kpop", "케이팝", "멜론", "melon", "seoul", "idol", "한국"),
        "style": "melodic",
        "bpm": 122,
        "key": {"tonic": "G", "scale": "minor"},
        "progressions": [[0, 5, 2, 6], [0, 3, 5, 4]],
        "fx": {"reverb": 0.26, "delay": 0.24, "cutoff": 6800},
        "leadWave": "sawtooth",
        "padWave": "piano",
        "bassWave": "bass808",
    },
    "jpop": {
        "keywords": ("j-pop", "jpop", "city pop", "citypop", "tokyo", "anime", "シティポップ", "日本", "アニソン"),
        "style": "melodic",
        "bpm": 114,
        "key": {"tonic": "E", "scale": "major"},
        "progressions": [[3, 4, 2, 5], [1, 4, 0, 5]],
        "fx": {"reverb": 0.32, "delay": 0.26, "cutoff": 5600},
        "leadWave": "rhodes",
        "padWave": "rhodes",
        "bassWave": "sawtooth",
    },
    "cpop": {
        "keywords": ("c-pop", "cpop", "mandopop", "cantopop", "qq music", "netease", "华语", "国风", "中文", "流行"),
        "style": "balanced",
        "bpm": 88,
        "key": {"tonic": "C", "scale": "major"},
        "progressions": [[0, 4, 5, 2], [3, 4, 2, 5]],
        "fx": {"reverb": 0.38, "delay": 0.24, "cutoff": 4200},
        "leadWave": "piano",
        "padWave": "piano",
        "bassWave": "sine",
    },
    "reggaeton": {
        "keywords": ("reggaeton", "latin", "perreo", "dembow", "urbano", "español", "latino", "bad bunny"),
        "style": "beat",
        "bpm": 96,
        "key": {"tonic": "A", "scale": "minor"},
        "progressions": [[0, 5, 3, 4], [0, 6, 5, 4]],
        "fx": {"reverb": 0.28, "delay": 0.22, "cutoff": 4400},
        "leadWave": "guitar",
        "padWave": "rhodes",
        "bassWave": "bass808",
    },
    "afrobeats": {
        "keywords": ("afrobeats", "afrobeat", "amapiano", "lagos", "burna", "wizkid", "log drum", "afro"),
        "style": "beat",
        "bpm": 112,
        "key": {"tonic": "D", "scale": "minor"},
        "progressions": [[0, 5, 3, 4], [0, 3, 4, 0]],
        "fx": {"reverb": 0.30, "delay": 0.26, "cutoff": 4600},
        "leadWave": "guitar",
        "padWave": "rhodes",
        "bassWave": "bass808",
    },
}


def parse_prompt(
    prompt: str,
    bpm_override: Optional[int] = None,
    key_override: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    lower = prompt.lower()

    genre = "neosoul"
    best_hits = 0
    for name, prof in GENRE_PROFILES.items():
        hits = sum(1 for kw in prof["keywords"] if kw in lower)
        if hits > best_hits:
            best_hits = hits
            genre = name

    profile = GENRE_PROFILES[genre]

    # Parse explicit BPM like "96 bpm" or "128bpm"
    bpm = profile["bpm"]
    bpm_match = re.search(r"\b(\d{2,3})\s*bpm\b", lower)
    if bpm_match:
        bpm = max(70, min(180, int(bpm_match.group(1))))
    if bpm_override is not None:
        bpm = max(70, min(180, int(bpm_override)))

    # Parse explicit key like "F minor", "C# maj", "Bb minor"
    key = dict(profile["key"])
    key_match = re.search(r"\b([a-g][#b]?)\s*(major|maj|minor|min)\b", lower)
    if key_match:
        raw_tonic = key_match.group(1).upper()
        tonic = FLAT_TO_SHARP.get(raw_tonic, raw_tonic)
        scale = "minor" if key_match.group(2).startswith("min") else "major"
        if tonic in TONICS:
            key = {"tonic": tonic, "scale": scale}
    else:
        if any(w in lower for w in ("sad", "dark", "moody", "melancholy", "late")):
            key["scale"] = "minor"
        elif any(w in lower for w in ("happy", "bright", "uplifting", "sunny", "joy")):
            key["scale"] = "major"
    if key_override is not None:
        key = dict(key_override)

    energy = 0.65
    mood = "balanced"
    if any(w in lower for w in ("chill", "soft", "gentle", "quiet", "dreamy", "calm")):
        energy = 0.45
        mood = "chill"
    elif any(w in lower for w in ("hype", "hard", "energetic", "banger", "fast", "intense")):
        energy = 0.85
        mood = "energetic"
    elif any(w in lower for w in ("dark", "moody", "sad", "deep")):
        energy = 0.58
        mood = "moody"

    # Build a clean UTF-8 title (supports Latin, Korean, Chinese, Japanese, etc.)
    words = [w for w in re.findall(r"[^\s,.;:!?/\\]+", prompt) if w][:5]
    while len(words) > 1 and words[-1].lower() in {"in", "at", "with", "of", "for", "on", "to", "a", "an", "the"}:
        words.pop()
    title = " ".join(w[0].upper() + w[1:] if w[0].isascii() else w for w in words)[:48] if words else f"AI {genre.title()} Sketch"

    return {
        "title": title,
        "genre": genre,
        "style": profile["style"],
        "mood": mood,
        "energy": energy,
        "bpm": bpm,
        "key": key,
        "profile": profile,
    }


def _scale_pitch(tonic_idx: int, scale_intervals: Tuple[int, ...], degree: int, octave: int) -> int:
    oct_shift, deg = divmod(degree, len(scale_intervals))
    pitch = 12 * (octave + 1 + oct_shift) + tonic_idx + scale_intervals[deg]
    return max(24, min(108, pitch))


def _dedupe_overlaps(notes: List[Dict[str, Any]], length_ticks: int) -> List[Dict[str, Any]]:
    by_pitch: Dict[int, List[Dict[str, Any]]] = {}
    for n in notes:
        if n["startTick"] < 0 or n["startTick"] >= length_ticks:
            continue
        by_pitch.setdefault(n["pitch"], []).append(dict(n))

    clean: List[Dict[str, Any]] = []
    for pitch, group in by_pitch.items():
        group.sort(key=lambda x: x["startTick"])
        for i, n in enumerate(group):
            end = min(length_ticks, n["startTick"] + n["durationTicks"])
            if i + 1 < len(group):
                end = min(end, group[i + 1]["startTick"])
            if end > n["startTick"]:
                n["durationTicks"] = end - n["startTick"]
                clean.append(n)
    clean.sort(key=lambda x: (x["startTick"], x["pitch"]))
    return clean


def _build_drums(genre: str, bars: int, energy: float, rng: Random) -> List[Dict[str, Any]]:
    notes: List[Dict[str, Any]] = []
    idx = 0

    def add(pitch: int, tick: int, dur: int, vel: int) -> None:
        nonlocal idx
        idx += 1
        notes.append(
            {
                "id": f"d-{idx}",
                "pitch": pitch,
                "startTick": tick,
                "durationTicks": dur,
                "velocity": max(20, min(127, vel)),
            }
        )

    for bar in range(bars):
        base = bar * TICKS_PER_BAR
        if genre == "house":
            for beat in range(4):
                add(KICK, base + beat * PPQ, 120, 114)
            add(CLAP, base + PPQ, 120, 102)
            add(CLAP, base + 3 * PPQ, 120, 104)
            for eighth in range(8):
                is_off = eighth % 2 == 1
                add(HAT_OPEN if is_off else HAT_CLOSED, base + eighth * 240, 120, 88 if is_off else 64)
        elif genre == "trap":
            for step in (0, 6, 10) if bar % 2 == 0 else (0, 3, 10, 14):
                add(KICK, base + step * 120, 120, 116)
            add(SNARE, base + 2 * PPQ, 120, 108)
            for step in range(16):
                if step % 2 == 0 or (energy > 0.6 and rng.random() < 0.45):
                    add(HAT_CLOSED, base + step * 120, 120, 74 + (14 if step % 4 == 0 else 0))
            if bar == bars - 1:
                add(HAT_OPEN, base + 14 * 120, 240, 86)
        elif genre == "lofi":
            for step in (0, 7, 10):
                add(KICK, base + step * 120, 120, 96)
            add(SNARE, base + PPQ, 120, 84)
            add(SNARE, base + 3 * PPQ, 120, 88)
            for eighth in range(8):
                if rng.random() < 0.85:
                    add(HAT_CLOSED, base + eighth * 240, 120, 56 + (10 if eighth % 2 == 0 else 0))
        elif genre == "synthwave":
            add(KICK, base, 120, 112)
            add(KICK, base + 2 * PPQ, 120, 110)
            if bar % 2 == 1:
                add(KICK, base + 10 * 120, 120, 100)
            add(SNARE, base + PPQ, 120, 106)
            add(SNARE, base + 3 * PPQ, 120, 108)
            for eighth in range(8):
                add(HAT_CLOSED, base + eighth * 240, 120, 70 + (12 if eighth % 2 == 0 else 0))
        elif genre == "reggaeton":
            # Authentic Dembow groove: kick on 1,2,3,4; snare on offbeat 16ths (3,6,11,14)
            for beat in range(4):
                add(KICK, base + beat * PPQ, 120, 114)
            for step in (3, 6, 11, 14):
                add(SNARE, base + step * 120, 120, 102)
            for eighth in range(8):
                add(HAT_CLOSED, base + eighth * 240, 120, 62)
        elif genre == "afrobeats":
            # Afrobeats / Amapiano syncopated groove
            for step in (0, 6, 8, 14):
                add(KICK, base + step * 120, 120, 110)
            for step in (3, 10):
                add(CLAP, base + step * 120, 120, 96)
            for step in range(16):
                if step % 2 == 0 or step in (3, 7, 11, 15):
                    add(HAT_CLOSED, base + step * 120, 120, 58 + (16 if step % 4 == 0 else 0))
        elif genre == "kpop":
            for beat in range(4):
                add(KICK, base + beat * PPQ, 120, 112)
            add(CLAP, base + PPQ, 120, 104)
            add(CLAP, base + 3 * PPQ, 120, 106)
            for step in range(0, 16, 2):
                add(HAT_OPEN if step in (6, 14) else HAT_CLOSED, base + step * 120, 120, 82 if step in (6, 14) else 66)
        else:  # pop / neosoul / jpop / cpop
            for step in (0, 6, 8) if genre == "pop" else (0, 7, 10):
                add(KICK, base + step * 120, 120, 104)
            add(SNARE, base + PPQ, 120, 94)
            add(SNARE, base + 3 * PPQ, 120, 98)
            for eighth in range(8):
                add(HAT_CLOSED, base + eighth * 240, 120, 66 + (10 if eighth % 2 == 0 else 0))

    return _dedupe_overlaps(notes, bars * TICKS_PER_BAR)


def compose(
    prompt: str,
    bars: int = 4,
    seed: Optional[int] = None,
    bpm: Optional[int] = None,
    key: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    resolved_seed = secrets.randbelow(MAX_SEED + 1) if seed is None else int(seed)
    rng = Random(resolved_seed)
    bars = max(1, min(8, int(bars)))
    length_ticks = bars * TICKS_PER_BAR

    parsed = parse_prompt(prompt, bpm_override=bpm, key_override=key)
    profile = parsed["profile"]
    tonic_idx = TONICS.index(parsed["key"]["tonic"])
    scale_intervals = SCALES[parsed["key"]["scale"]]
    energy = parsed["energy"]
    genre = parsed["genre"]

    progression = profile["progressions"][rng.randrange(len(profile["progressions"]))]

    # 1. Harmony / Chords track (7th chords in lofi/neosoul, triads otherwise)
    chord_notes: List[Dict[str, Any]] = []
    cid = 0
    for bar in range(bars):
        deg = progression[bar % len(progression)]
        base = bar * TICKS_PER_BAR
        chord_degrees = (deg, deg + 2, deg + 4, deg + 6) if genre in ("lofi", "neosoul") else (deg, deg + 2, deg + 4)
        vel = int(64 + energy * 24)
        if genre == "house":
            for hit in (240, 720, 1200, 1680):
                for d in chord_degrees:
                    cid += 1
                    chord_notes.append(
                        {
                            "id": f"h-{cid}",
                            "pitch": _scale_pitch(tonic_idx, scale_intervals, d, 4),
                            "startTick": base + hit,
                            "durationTicks": 240,
                            "velocity": vel,
                        }
                    )
        else:
            dur = TICKS_PER_BAR - 120
            for d in chord_degrees:
                cid += 1
                chord_notes.append(
                    {
                        "id": f"h-{cid}",
                        "pitch": _scale_pitch(tonic_idx, scale_intervals, d, 4),
                        "startTick": base,
                        "durationTicks": dur,
                        "velocity": vel,
                    }
                )

    # 2. Bass track
    bass_notes: List[Dict[str, Any]] = []
    bid = 0
    for bar in range(bars):
        deg = progression[bar % len(progression)]
        base = bar * TICKS_PER_BAR
        root_pitch = _scale_pitch(tonic_idx, scale_intervals, deg, 2)
        fifth_pitch = _scale_pitch(tonic_idx, scale_intervals, deg + 4, 2)
        vel = int(88 + energy * 26)
        if genre == "synthwave":
            for eighth in range(8):
                bid += 1
                bass_notes.append(
                    {
                        "id": f"b-{bid}",
                        "pitch": root_pitch,
                        "startTick": base + eighth * 240,
                        "durationTicks": 200,
                        "velocity": vel if eighth % 2 == 0 else vel - 12,
                    }
                )
        elif genre == "house":
            for step, p, dur in ((0, root_pitch, 240), (3, root_pitch, 120), (6, fifth_pitch, 240), (10, root_pitch, 240), (14, fifth_pitch, 120)):
                bid += 1
                bass_notes.append(
                    {"id": f"b-{bid}", "pitch": p, "startTick": base + step * 120, "durationTicks": dur, "velocity": vel}
                )
        else:
            for step, p, dur in ((0, root_pitch, 720), (8, root_pitch, 480), (14, fifth_pitch, 240)):
                bid += 1
                bass_notes.append(
                    {"id": f"b-{bid}", "pitch": p, "startTick": base + step * 120, "durationTicks": dur, "velocity": vel}
                )

    # 3. Lead Melody track (Markov stepwise walk anchored to chord tones on downbeats)
    lead_notes: List[Dict[str, Any]] = []
    lid = 0
    current_deg = progression[0]
    motif_steps = [0, 2, 4, 7, 10, 12, 14] if energy >= 0.6 else [0, 4, 7, 12]
    for bar in range(bars):
        deg = progression[bar % len(progression)]
        base = bar * TICKS_PER_BAR
        for idx_s, step in enumerate(motif_steps):
            if idx_s > 0 and rng.random() > (0.55 + energy * 0.35):
                continue
            if idx_s == 0:
                current_deg = deg + rng.choice([0, 2, 4])
            else:
                delta = rng.choices([-2, -1, 0, 1, 2], weights=[1, 3, 1, 3, 1])[0]
                current_deg = max(0, min(10, current_deg + delta))
            dur = rng.choice([240, 360, 480]) if energy < 0.7 else rng.choice([120, 240, 360])
            lid += 1
            lead_notes.append(
                {
                    "id": f"l-{lid}",
                    "pitch": _scale_pitch(tonic_idx, scale_intervals, current_deg, 5),
                    "startTick": base + step * 120,
                    "durationTicks": dur,
                    "velocity": int(80 + energy * 24 + rng.randint(-8, 8)),
                }
            )

    # 4. Drum track
    drum_notes = _build_drums(genre, bars, energy, rng)

    tracks = [
        {"id": "trk-lead", "name": "Lead", "role": "lead", "wave": profile["leadWave"], "pitch": 72, "color": "#54cbb1", "volume": 0.72, "muted": False, "solo": False, "pan": 0},
        {"id": "trk-harmony", "name": "Harmony", "role": "pad", "wave": profile["padWave"], "pitch": 64, "color": "#e1ad54", "volume": 0.56, "muted": False, "solo": False, "pan": -0.12},
        {"id": "trk-bass", "name": "Bass", "role": "bass", "wave": profile["bassWave"], "pitch": 48, "color": "#e78292", "volume": 0.68, "muted": False, "solo": False, "pan": 0},
        {"id": "trk-drums", "name": "Drums", "role": "drums", "wave": "square", "pitch": KICK, "color": "#89b5e8", "volume": 0.74, "muted": False, "solo": False, "pan": 0.08},
    ]

    clips = [
        {"id": "clp-lead", "trackId": "trk-lead", "name": f"Lead - {parsed['title']}", "startTick": 0, "lengthTicks": length_ticks, "notes": _dedupe_overlaps(lead_notes, length_ticks)},
        {"id": "clp-harmony", "trackId": "trk-harmony", "name": f"Harmony - {parsed['title']}", "startTick": 0, "lengthTicks": length_ticks, "notes": _dedupe_overlaps(chord_notes, length_ticks)},
        {"id": "clp-bass", "trackId": "trk-bass", "name": f"Bass - {parsed['title']}", "startTick": 0, "lengthTicks": length_ticks, "notes": _dedupe_overlaps(bass_notes, length_ticks)},
        {"id": "clp-drums", "trackId": "trk-drums", "name": f"Drums - {parsed['title']}", "startTick": 0, "lengthTicks": length_ticks, "notes": drum_notes},
    ]

    return {
        "apiVersion": "2.0",
        "title": parsed["title"],
        "prompt": prompt,
        "genre": genre,
        "mood": parsed["mood"],
        "style": parsed["style"],
        "bpm": parsed["bpm"],
        "key": parsed["key"],
        "bars": bars,
        "lengthTicks": length_ticks,
        "seed": resolved_seed,
        "fx": profile["fx"],
        "tracks": tracks,
        "clips": clips,
    }
