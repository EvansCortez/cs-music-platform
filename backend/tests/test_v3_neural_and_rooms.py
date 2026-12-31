import base64
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_neural_status_and_compose_audio_returns_valid_stereo_wav():
    sres = client.get("/v2/neural/status")
    assert sres.status_code == 200
    assert "provider" in sres.json()

    res = client.post(
        "/v2/compose-audio",
        json={
            "prompt": "warm neon synthwave anthem in D minor at 110 bpm",
            "bars": 2,
            "seed": 19,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["bpm"] == 110
    assert data["key"] == {"tonic": "D", "scale": "minor"}
    assert data["mimeType"] == "audio/wav"
    assert len(data["lyrics"]) > 10
    raw_wav = base64.b64decode(data["audioBase64"])
    assert raw_wav[:4] == b"RIFF"
    assert raw_wav[8:12] == b"WAVE"
    assert len(raw_wav) > 10000


def test_jam_rooms_isolate_peers_and_relay_project_sync():
    with client.websocket_connect("/v2/bridge?room=alpha") as p1:
        assert p1.receive_json()["room"] == "alpha"
        p1.send_json({"type": "hello", "role": "studio", "name": "Producer A"})
        assert p1.receive_json()["studioCount"] == 1

        with client.websocket_connect("/v2/bridge?room=alpha") as p2:
            assert p2.receive_json()["room"] == "alpha"
            assert p1.receive_json()["connected"] == 2

            # Relay full collaborative project sync within room alpha
            p1.send_json({"type": "project", "project": {"name": "Jam 1", "bpm": 122}})
            msg = p2.receive_json()
            assert msg["type"] == "project"
            assert msg["room"] == "alpha"
            assert msg["project"]["bpm"] == 122

        # Separate room beta stays isolated
        status_beta = client.get("/v2/bridge/status?room=beta").json()
        assert status_beta["connected"] == 0
