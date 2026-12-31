import base64
from fastapi.testclient import TestClient

import platforms
from main import app
from tests.test_ingest_midi import _build_sample_midi

client = TestClient(app)


def test_compose_parses_prompt_and_generates_deterministic_4_track_song():
    payload = {
        "prompt": "dreamy late-night lo-fi chill beat in F minor at 86 bpm",
        "bars": 4,
        "seed": 77,
    }
    res1 = client.post("/v2/compose", json=payload)
    res2 = client.post("/v2/compose", json=payload)
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1 == res2.json()
    assert data1["genre"] == "lofi"
    assert data1["bpm"] == 86
    assert data1["key"] == {"tonic": "F", "scale": "minor"}
    assert data1["bars"] == 4
    assert len(data1["tracks"]) == 4
    assert len(data1["clips"]) == 4
    assert all(len(c["notes"]) > 0 for c in data1["clips"])
    assert any(t["role"] == "drums" for t in data1["tracks"])


def test_ingest_midi_endpoint_parses_uploaded_base64_midi():
    raw = _build_sample_midi(ppq=240, bpm=124)
    res = client.post(
        "/v2/ingest-midi",
        json={
            "filename": "my-song.mid",
            "dataBase64": base64.b64encode(raw).decode("ascii"),
            "style": "melodic",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["bpm"] == 124
    assert data["ppq"] == 480
    assert len(data["clips"]) == 1


def test_platforms_status_and_search(monkeypatch):
    res = client.get("/v2/platforms")
    assert res.status_code == 200
    ids = {p["id"] for p in res.json()["platforms"]}
    assert {"apple-music", "deezer", "spotify", "soundcloud", "youtube-music", "untitled-release"} <= ids

    monkeypatch.setattr(
        platforms,
        "search_apple_music",
        lambda q, limit=6: {
            "source": "apple-music",
            "query": q,
            "results": [
                {
                    "id": "123",
                    "source": "Apple Music",
                    "title": "Blinding Lights",
                    "artist": "The Weeknd",
                    "album": "After Hours",
                    "genre": "R&B/Soul",
                    "bpm": None,
                    "artworkUrl": "https://example.com/art.jpg",
                    "previewUrl": "https://example.com/prev.m4a",
                    "trackUrl": "https://music.apple.com/123",
                    "durationMs": 200000,
                    "releaseDate": "2019-11-29",
                    "explicit": False,
                }
            ],
        },
    )
    monkeypatch.setattr(
        platforms,
        "search_deezer",
        lambda q, limit=6: {
            "source": "deezer",
            "query": q,
            "results": [
                {
                    "id": "456",
                    "source": "Deezer",
                    "title": "One More Time",
                    "artist": "Daft Punk",
                    "album": "Discovery",
                    "genre": "",
                    "bpm": 123,
                    "artworkUrl": "https://example.com/dp.jpg",
                    "previewUrl": "https://example.com/dp.mp3",
                    "trackUrl": "https://deezer.com/track/456",
                    "durationMs": 320000,
                    "releaseDate": "",
                    "explicit": False,
                }
            ],
        },
    )
    sres = client.get("/v2/platforms/search?q=Blinding+Lights&source=apple-music")
    assert sres.status_code == 200
    assert sres.json()["results"][0]["title"] == "Blinding Lights"

    dres = client.get("/v2/platforms/search?q=Daft+Punk&source=deezer")
    assert dres.status_code == 200
    assert dres.json()["results"][0]["bpm"] == 123

    # Spotify without env credentials returns clear 400 guidance
    monkeypatch.delenv("SPOTIFY_CLIENT_ID", raising=False)
    monkeypatch.delenv("SPOTIFY_CLIENT_SECRET", raising=False)
    platforms._spotify_token_cache["token"] = None
    sp_res = client.get("/v2/platforms/search?q=Daft+Punk&source=spotify")
    assert sp_res.status_code == 400
    assert "SPOTIFY_CLIENT_ID" in sp_res.json()["detail"]
