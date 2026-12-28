from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_bridge_status_empty():
    res = client.get("/v2/bridge/status")
    assert res.status_code == 200
    data = res.json()
    assert data["connected"] == 0
    assert data["studioCount"] == 0
    assert data["pluginCount"] == 0


def test_bridge_relays_midi_sync_and_voice_between_studio_and_plugin():
    with client.websocket_connect("/v2/bridge") as studio:
        first_peers = studio.receive_json()
        assert first_peers["type"] == "peers"
        studio.send_json(
            {"type": "hello", "role": "studio", "name": "Session Studio"}
        )
        studio_hello = studio.receive_json()
        assert studio_hello["studioCount"] == 1

        with client.websocket_connect("/v2/bridge") as plugin:
            # Both receive peers update on connect
            assert plugin.receive_json()["type"] == "peers"
            assert studio.receive_json()["type"] == "peers"

            plugin.send_json(
                {
                    "type": "hello",
                    "role": "plugin",
                    "name": "CSMusicSynth VST3",
                    "capabilities": ["midi", "sync", "voice"],
                }
            )
            p_status = plugin.receive_json()
            s_status = studio.receive_json()
            assert p_status["pluginCount"] == 1
            assert s_status["pluginCount"] == 1

            # Studio sends real-time MIDI note on -> plugin receives it
            studio.send_json(
                {"type": "midi", "bytes": [0x90, 60, 100], "channel": 0}
            )
            midi_msg = plugin.receive_json()
            assert midi_msg["type"] == "midi"
            assert midi_msg["bytes"] == [0x90, 60, 100]
            assert midi_msg["fromRole"] == "studio"

            # Studio sends DAW sync transport -> plugin receives it
            studio.send_json(
                {
                    "type": "sync",
                    "state": "play",
                    "bpm": 124,
                    "ppq": 480,
                    "positionTick": 0,
                }
            )
            sync_msg = plugin.receive_json()
            assert sync_msg["type"] == "sync"
            assert sync_msg["bpm"] == 124
            assert sync_msg["state"] == "play"

            # Studio sends plugin synth voice params -> plugin receives them
            studio.send_json(
                {
                    "type": "voice",
                    "waveform": "sawtooth",
                    "cutoff": 1800,
                    "resonance": 3.5,
                    "attack": 0.02,
                    "release": 0.25,
                }
            )
            voice_msg = plugin.receive_json()
            assert voice_msg["type"] == "voice"
            assert voice_msg["cutoff"] == 1800
            assert voice_msg["waveform"] == "sawtooth"

            # Ping/pong works
            studio.send_json({"type": "ping", "ts": 1234})
            assert studio.receive_json() == {"type": "pong", "ts": 1234}

            # Unknown type returns error frame
            studio.send_json({"type": "unknown"})
            err = studio.receive_json()
            assert err["type"] == "error"
