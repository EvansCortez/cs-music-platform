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
        lambda q, limit=6, country="US": {
            "source": "apple-music",
            "country": country,
            "query": q,
            "results": [
                {
                    "id": "123",
                    "source": f"Apple Music ({country})",
                    "country": country,
                    "title": "Blinding Lights" if country == "US" else "Super Shy",
                    "artist": "The Weeknd" if country == "US" else "NewJeans",
                    "album": "After Hours",
                    "genre": "K-Pop" if country == "KR" else "R&B/Soul",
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

    # Regional hubs (Melon KR, QQ Music CN/TW) route cleanly
    kr_res = client.get("/v2/platforms/search?q=%EB%89%B4%EC%A7%84%EC%8A%A4&source=melon")
    assert kr_res.status_code == 200
    assert kr_res.json()["country"] == "KR"
    assert kr_res.json()["results"][0]["title"] == "Super Shy"


def test_multilingual_international_genres_compose_cleanly():
    kpop = client.post("/v2/compose", json={"prompt": "멜론 스타일 케이팝 댄스", "bars": 2, "seed": 11}).json()
    assert kpop["genre"] == "kpop"
    assert kpop["bpm"] == 122

    cpop = client.post("/v2/compose", json={"prompt": "QQ音乐 华语抒情流行", "bars": 2, "seed": 12}).json()
    assert cpop["genre"] == "cpop"
    assert cpop["bpm"] == 88

    reg = client.post("/v2/compose", json={"prompt": "reggaeton dembow latino", "bars": 2, "seed": 13}).json()
    assert reg["genre"] == "reggaeton"
    assert reg["bpm"] == 96
