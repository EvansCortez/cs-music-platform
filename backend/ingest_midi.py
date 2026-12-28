"""Zero-dependency Standard MIDI File (SMF) ingestion tool for Phase 2.

Parses Format-0 and Format-1 .mid files into 480-PPQ clip dictionaries
compatible with backend/quality/clips.json and v2_schema.GenerateRequest.

Usage, from backend/:
    python ingest_midi.py path/to/song.mid --style balanced --out ingested.json
"""

import argparse
import json
import math
import struct
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from v2_schema import MAX_CLIP_TICKS, MAX_NOTES_PER_CLIP, PPQ, TICKS_PER_BAR

ROLE_KEYWORDS = (
    ("drums", ("drum", "perc", "kit", "kick", "snare", "hat", "beat")),
    ("bass", ("bass", "sub", "808")),
    ("lead", ("lead", "melody", "vocal", "vox", "flute", "guitar")),
    ("chords", ("chord", "piano", "keys", "rhodes", "ep", "organ")),
    ("pad", ("pad", "harmony", "string", "synth", "atmo")),
)

MAJOR_KEY_NAMES = {
    -7: "B", -6: "F#", -5: "C#", -4: "G#", -3: "D#", -2: "A#", -1: "F",
    0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B", 6: "F#", 7: "C#",
}
MINOR_KEY_NAMES = {
    -7: "G#", -6: "D#", -5: "A#", -4: "F", -3: "C", -2: "G", -1: "D",
    0: "A", 1: "E", 2: "B", 3: "F#", 4: "C#", 5: "G#", 6: "D#", 7: "A#",
}


def _read_vlq(data: bytes, offset: int) -> Tuple[int, int]:
    value = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value = (value << 7) | (byte & 0x7F)
        if not (byte & 0x80):
            return value, offset
    raise ValueError("Truncated variable-length quantity in MIDI data.")


def infer_role(track_name: str, pitches: List[int], is_drum_channel: bool = False) -> str:
    if is_drum_channel:
        return "drums"
    lower = track_name.lower()
    for role, keywords in ROLE_KEYWORDS:
        if any(k in lower for k in keywords):
            return role
    if pitches:
        avg_pitch = sum(pitches) / len(pitches)
        if avg_pitch < 52:
            return "bass"
        if avg_pitch >= 64:
            return "lead"
    return "other"


def _resolve_overlaps(notes: List[Tuple[int, int, int, int]]) -> List[List[int]]:
    """Ensure same-pitch notes never overlap (required by v2_schema.Clip)."""
    by_pitch: Dict[int, List[Tuple[int, int, int, int]]] = {}
    for pitch, start, dur, vel in notes:
        by_pitch.setdefault(pitch, []).append((pitch, start, dur, vel))

    resolved: List[List[int]] = []
    for pitch, group in by_pitch.items():
        group.sort(key=lambda n: n[1])
        for idx, (p, start, dur, vel) in enumerate(group):
            end = start + dur
            if idx + 1 < len(group):
                next_start = group[idx + 1][1]
                if end > next_start:
                    end = next_start
            if end > start:
                resolved.append([p, start, end - start, vel])

    resolved.sort(key=lambda n: (n[1], n[0]))
    return resolved[:MAX_NOTES_PER_CLIP]


def ingest_midi_bytes(
    data: bytes,
    *,
    name_prefix: str = "midi",
    style: str = "balanced",
    max_bars: int = 8,
) -> Dict[str, Any]:
    """Parse SMF bytes and return metadata plus v2-compatible quality clip dicts."""
    if len(data) < 14 or data[0:4] != b"MThd":
        raise ValueError("Invalid MIDI file: missing MThd header.")

    header_len, fmt, num_tracks, division = struct.unpack(">IHHH", data[4:14])
    if division & 0x8000:
        raise ValueError("SMPTE timecode division is not supported.")
    if division <= 0:
        raise ValueError("Invalid PPQ division in MIDI header.")

    offset = 8 + header_len
    scale = PPQ / float(division)
    bpm = 120
    key: Optional[Dict[str, str]] = None
    max_ticks = min(MAX_CLIP_TICKS, max_bars * TICKS_PER_BAR)
    clips: List[Dict[str, Any]] = []

    for track_idx in range(num_tracks):
        if offset + 8 > len(data) or data[offset : offset + 4] != b"MTrk":
            break
        track_len = struct.unpack(">I", data[offset + 4 : offset + 8])[0]
        track_end = min(len(data), offset + 8 + track_len)
        pos = offset + 8
        offset = track_end

        tick = 0
        running_status = 0
        track_name = f"Track {track_idx + 1}"
        active: Dict[Tuple[int, int], Tuple[int, int]] = {}
        raw_notes: List[Tuple[int, int, int, int]] = []
        drum_hits = 0

        while pos < track_end:
            delta, pos = _read_vlq(data, pos)
            tick += delta
            if pos >= track_end:
                break

            status = data[pos]
            if status < 0x80:
                status = running_status
            else:
                pos += 1
                if status < 0xF0:
                    running_status = status

            if status == 0xFF:
                if pos >= track_end:
                    break
                meta_type = data[pos]
                pos += 1
                meta_len, pos = _read_vlq(data, pos)
                meta_bytes = data[pos : pos + meta_len]
                pos += meta_len

                if meta_type == 0x03 and meta_bytes:
                    track_name = meta_bytes.decode("utf-8", errors="replace").strip() or track_name
                elif meta_type == 0x51 and len(meta_bytes) == 3:
                    us_per_beat = (meta_bytes[0] << 16) | (meta_bytes[1] << 8) | meta_bytes[2]
                    if us_per_beat > 0:
                        bpm = max(40, min(240, int(round(60_000_000 / us_per_beat))))
                elif meta_type == 0x59 and len(meta_bytes) == 2:
                    sf = struct.unpack("b", meta_bytes[0:1])[0]
                    mi = meta_bytes[1]
                    tonic = (MINOR_KEY_NAMES if mi else MAJOR_KEY_NAMES).get(sf, "C")
                    key = {"tonic": tonic, "scale": "minor" if mi else "major"}
            elif status in (0xF0, 0xF7):
                sysex_len, pos = _read_vlq(data, pos)
                pos += sysex_len
            else:
                event_type = status & 0xF0
                channel = status & 0x0F
                if event_type in (0xC0, 0xD0):
                    pos += 1
                elif event_type in (0x80, 0x90, 0xA0, 0xB0, 0xE0):
                    if pos + 2 > track_end:
                        break
                    d1, d2 = data[pos], data[pos + 1]
                    pos += 2
                    scaled_tick = int(round(tick * scale))
                    if event_type == 0x90 and d2 > 0:
                        if channel == 9:
                            drum_hits += 1
                        if (channel, d1) in active:
                            prev_start, prev_vel = active.pop((channel, d1))
                            dur = max(1, scaled_tick - prev_start)
                            if prev_start < max_ticks:
                                raw_notes.append((d1, prev_start, min(dur, max_ticks - prev_start), prev_vel))
                        active[(channel, d1)] = (scaled_tick, d2)
                    elif event_type == 0x80 or (event_type == 0x90 and d2 == 0):
                        if (channel, d1) in active:
                            prev_start, prev_vel = active.pop((channel, d1))
                            dur = max(1, scaled_tick - prev_start)
                            if prev_start < max_ticks:
                                raw_notes.append((d1, prev_start, min(dur, max_ticks - prev_start), prev_vel))
                else:
                    break

        if not raw_notes:
            continue

        notes = _resolve_overlaps(raw_notes)
        if not notes:
            continue

        last_end = max(n[1] + n[2] for n in notes)
        length_bars = max(1, min(max_bars, int(math.ceil(last_end / TICKS_PER_BAR))))
        length_ticks = length_bars * TICKS_PER_BAR
        clamped = [
            [p, s, min(d, length_ticks - s), v]
            for p, s, d, v in notes
            if s < length_ticks and min(d, length_ticks - s) > 0
        ]
        role = infer_role(track_name, [n[0] for n in clamped], is_drum_channel=drum_hits > len(clamped) / 2)
        slug = "".join(c if c.isalnum() else "-" for c in track_name.lower()).strip("-") or f"track-{track_idx}"
        clips.append(
            {
                "name": f"{name_prefix}-{slug}",
                "role": role,
                "style": style,
                "bpm": bpm,
                "key": key or {"tonic": "C", "scale": "major"},
                "lengthTicks": length_ticks,
                "notes": clamped,
            }
        )

    return {
        "format": fmt,
        "ppq": PPQ,
        "bpm": bpm,
        "key": key or {"tonic": "C", "scale": "major"},
        "clips": clips,
    }


def ingest_midi_file(
    path: Path,
    *,
    style: str = "balanced",
    max_bars: int = 8,
) -> Dict[str, Any]:
    return ingest_midi_bytes(
        path.read_bytes(),
        name_prefix=path.stem,
        style=style,
        max_bars=max_bars,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a Standard MIDI File into v2 quality clip format.")
    parser.add_argument("midi_file", type=Path, help="Path to input .mid file")
    parser.add_argument("--style", default="balanced", choices=["balanced", "melodic", "beat", "ambient"])
    parser.add_argument("--max-bars", type=int, default=8)
    parser.add_argument("--out", type=Path, default=None, help="Optional output JSON path")
    args = parser.parse_args()

    result = ingest_midi_file(args.midi_file, style=args.style, max_bars=args.max_bars)
    encoded = json.dumps(result, indent=2)
    if args.out:
        args.out.write_text(encoded + "\n", encoding="utf-8")
        print(f"Ingested {len(result['clips'])} clip(s) -> {args.out}")
    else:
        print(encoded)


if __name__ == "__main__":
    main()
