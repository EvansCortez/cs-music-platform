import struct
import pytest

import ingest_midi
import v2_generate
from v2_schema import GenerateRequest


def _vlq(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.insert(0, (n & 0x7F) | 0x80)
        n >>= 7
    return bytes(out)


def _track(events: bytes) -> bytes:
    body = events + b"\x00\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + body


def _build_sample_midi(ppq: int = 240, bpm: int = 128) -> bytes:
    tempo = int(round(60_000_000 / bpm))
    conductor = (
        b"\x00\xff\x51\x03"
        + bytes([(tempo >> 16) & 0xFF, (tempo >> 8) & 0xFF, tempo & 0xFF])
        + b"\x00\xff\x59\x02\xfd\x01"  # C minor (-3 flats, minor)
    )
    name = b"Lead Synth"
    lead = (
        b"\x00\xff\x03" + _vlq(len(name)) + name
        + b"\x00\x90\x48\x64"  # C5 on at tick 0
        + _vlq(ppq // 2) + b"\x80\x48\x00"  # off at 120 (scales to 240 at 480 PPQ)
        + _vlq(0) + b"\x90\x4b\x5a"  # D#5 on at tick 120
        + _vlq(ppq // 2) + b"\x80\x4b\x00"  # off at 240 (scales to 480 at 480 PPQ)
    )
    header = b"MThd" + struct.pack(">IHHH", 6, 1, 2, ppq)
    return header + _track(conductor) + _track(lead)


def test_ingest_midi_rescales_ppq_extracts_metadata_and_validates_v2():
    midi_bytes = _build_sample_midi(ppq=240, bpm=128)
    result = ingest_midi.ingest_midi_bytes(midi_bytes, name_prefix="demo", style="melodic")

    assert result["bpm"] == 128
    assert result["ppq"] == 480
    assert result["key"] == {"tonic": "C", "scale": "minor"}
    assert len(result["clips"]) == 1

    clip = result["clips"][0]
    assert clip["role"] == "lead"
    assert clip["lengthTicks"] == 1920
    assert clip["notes"] == [[72, 0, 240, 100], [75, 240, 240, 90]]

    # Must validate directly against v2_schema.GenerateRequest and generate a variation
    req = GenerateRequest.model_validate(
        {
            "mode": "variation",
            "style": clip["style"],
            "bpm": clip["bpm"],
            "key": clip["key"],
            "tracks": [{"id": "t1", "name": clip["name"], "role": clip["role"]}],
            "clips": [
                {
                    "id": "c1",
                    "trackId": "t1",
                    "startTick": 0,
                    "lengthTicks": clip["lengthTicks"],
                    "notes": [
                        {
                            "id": f"n{i}",
                            "pitch": p,
                            "startTick": s,
                            "durationTicks": d,
                            "velocity": v,
                        }
                        for i, (p, s, d, v) in enumerate(clip["notes"])
                    ],
                }
            ],
            "targetClipIds": ["c1"],
            "seed": 42,
        }
    )
    res = v2_generate.generate(req)
    assert len(res.candidates) == 1


def test_ingest_midi_rejects_invalid_header():
    with pytest.raises(ValueError, match="MThd"):
        ingest_midi.ingest_midi_bytes(b"not-a-midi-file")
