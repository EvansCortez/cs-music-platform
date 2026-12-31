"""Music platform connectors & live multi-platform catalog reference search.

Supports:
- Apple Music / iTunes Search API (live, free, no API key required)
- Deezer Public API (live, free, no API key required, with track BPM lookup)
- Spotify Web API (Client Credentials OAuth when SPOTIFY_CLIENT_ID &
  SPOTIFY_CLIENT_SECRET are configured in backend/.env)
- Connector status reporting for SoundCloud, YouTube Music, and the built-in
  [untitled]-style Release Studio & Distribution Pack.
"""

import base64
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except Exception:
    pass

_spotify_token_cache: Dict[str, Any] = {"token": None, "expires_at": 0.0}


def _spotify_configured() -> bool:
    return bool(os.getenv("SPOTIFY_CLIENT_ID") and os.getenv("SPOTIFY_CLIENT_SECRET"))


def platform_status() -> Dict[str, Any]:
    """Return connection capabilities for external music platforms."""
    return {
        "platforms": [
            {
                "id": "apple-music",
                "name": "Apple Music / iTunes",
                "connected": True,
                "mode": "live-catalog",
                "capabilities": ["search", "30s-preview", "artwork", "genre-reference"],
                "note": "Live catalog search active via public iTunes Search API (no key needed). Publishing requires an accredited distributor.",
            },
            {
                "id": "deezer",
                "name": "Deezer",
                "connected": True,
                "mode": "live-catalog",
                "capabilities": ["search", "30s-preview", "artwork", "bpm"],
                "note": "Live catalog search active via public Deezer API (no key needed) with track BPM lookup.",
            },
            {
                "id": "spotify",
                "name": "Spotify",
                "connected": _spotify_configured(),
                "mode": "live-oauth" if _spotify_configured() else "oauth-ready",
                "capabilities": ["catalog-search", "playlist-sync"],
                "envVars": ["SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET"],
                "note": "Set SPOTIFY_CLIENT_ID & SPOTIFY_CLIENT_SECRET in backend/.env (see .env.example) to activate live Spotify catalog search.",
            },
            {
                "id": "soundcloud",
                "name": "SoundCloud",
                "connected": bool(os.getenv("SOUNDCLOUD_CLIENT_ID")),
                "mode": "oauth-ready",
                "capabilities": ["track-upload", "stream-link"],
                "envVars": ["SOUNDCLOUD_CLIENT_ID"],
                "note": "Set SOUNDCLOUD_CLIENT_ID in backend/.env to enable SoundCloud OAuth integration.",
            },
            {
                "id": "youtube-music",
                "name": "YouTube Music",
                "connected": bool(os.getenv("YOUTUBE_API_KEY")),
                "mode": "oauth-ready",
                "capabilities": ["catalog-search", "release-metadata"],
                "envVars": ["YOUTUBE_API_KEY"],
                "note": "Set YOUTUBE_API_KEY in backend/.env to enable YouTube Data API search.",
            },
            {
                "id": "untitled-release",
                "name": "Release Studio & Distribution Pack",
                "connected": True,
                "mode": "built-in",
                "capabilities": ["listening-player", "cover-art", "mastered-wav", "distributor-manifest"],
                "note": "Built-in [untitled]-style listening player and distributor-ready WAV + release manifest bundle for Apple Music, Spotify, SoundCloud, and YouTube Music.",
            },
        ]
    }


def _http_json(url: str, headers: Optional[Dict[str, str]] = None, data: Optional[bytes] = None) -> Dict[str, Any]:
    req_headers = {"User-Agent": "CSMusicPlatform/2.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers)
    with urllib.request.urlopen(req, timeout=6) as resp:
        return json.loads(resp.read().decode("utf-8"))


def search_apple_music(query: str, limit: int = 6) -> Dict[str, Any]:
    """Query the public Apple Music / iTunes Search API for reference songs."""
    clean_q = query.strip()
    if not clean_q:
        return {"source": "apple-music", "query": "", "results": []}

    limit = max(1, min(15, int(limit)))
    params = urllib.parse.urlencode({"term": clean_q, "entity": "song", "limit": limit})
    raw = _http_json(f"https://itunes.apple.com/search?{params}")

    results: List[Dict[str, Any]] = []
    for item in raw.get("results", []):
        artwork = item.get("artworkUrl100", "")
        results.append(
            {
                "id": str(item.get("trackId", "")),
                "source": "Apple Music",
                "title": item.get("trackName", "Untitled"),
                "artist": item.get("artistName", "Unknown Artist"),
                "album": item.get("collectionName", ""),
                "genre": item.get("primaryGenreName", ""),
                "bpm": None,
                "artworkUrl": artwork.replace("100x100bb", "300x300bb") if artwork else "",
                "previewUrl": item.get("previewUrl", ""),
                "trackUrl": item.get("trackViewUrl", ""),
                "durationMs": item.get("trackTimeMillis", 0),
                "releaseDate": (item.get("releaseDate") or "")[:10],
                "explicit": item.get("trackExplicitness") == "explicit",
            }
        )

    return {"source": "apple-music", "query": clean_q, "results": results}


def search_deezer(query: str, limit: int = 6) -> Dict[str, Any]:
    """Query the free, key-free Deezer Public API (with per-track BPM when available)."""
    clean_q = query.strip()
    if not clean_q:
        return {"source": "deezer", "query": "", "results": []}

    limit = max(1, min(15, int(limit)))
    params = urllib.parse.urlencode({"q": clean_q, "limit": limit})
    raw = _http_json(f"https://api.deezer.com/search?{params}")

    results: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw.get("data", [])):
        track_id = item.get("id")
        bpm = None
        # Fetch BPM for the top 3 matches to keep search latency crisp
        if track_id and idx < 3:
            try:
                detail = _http_json(f"https://api.deezer.com/track/{track_id}")
                raw_bpm = detail.get("bpm")
                if isinstance(raw_bpm, (int, float)) and raw_bpm > 0:
                    bpm = int(round(raw_bpm))
            except Exception:
                bpm = None

        album = item.get("album") or {}
        artist = item.get("artist") or {}
        results.append(
            {
                "id": str(track_id or ""),
                "source": "Deezer",
                "title": item.get("title", "Untitled"),
                "artist": artist.get("name", "Unknown Artist"),
                "album": album.get("title", ""),
                "genre": "",
                "bpm": bpm,
                "artworkUrl": album.get("cover_medium") or album.get("cover") or "",
                "previewUrl": item.get("preview", ""),
                "trackUrl": item.get("link", ""),
                "durationMs": int(item.get("duration", 0)) * 1000,
                "releaseDate": "",
                "explicit": bool(item.get("explicit_lyrics")),
            }
        )

    return {"source": "deezer", "query": clean_q, "results": results}


def _get_spotify_token() -> str:
    now = time.time()
    if _spotify_token_cache["token"] and now < _spotify_token_cache["expires_at"] - 30:
        return _spotify_token_cache["token"]

    client_id = os.getenv("SPOTIFY_CLIENT_ID", "")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        raise ValueError("Spotify credentials not configured. Set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET in backend/.env.")

    creds = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    payload = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode("utf-8")
    data = _http_json(
        "https://accounts.spotify.com/api/token",
        headers={
            "Authorization": f"Basic {creds}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data=payload,
    )
    token = data["access_token"]
    _spotify_token_cache["token"] = token
    _spotify_token_cache["expires_at"] = now + int(data.get("expires_in", 3600))
    return token


def search_spotify(query: str, limit: int = 6) -> Dict[str, Any]:
    """Query the Spotify Web API using Client Credentials OAuth."""
    clean_q = query.strip()
    if not clean_q:
        return {"source": "spotify", "query": "", "results": []}

    token = _get_spotify_token()
    limit = max(1, min(15, int(limit)))
    params = urllib.parse.urlencode({"q": clean_q, "type": "track", "limit": limit})
    raw = _http_json(
        f"https://api.spotify.com/v1/search?{params}",
        headers={"Authorization": f"Bearer {token}"},
    )

    results: List[Dict[str, Any]] = []
    for item in raw.get("tracks", {}).get("items", []):
        album = item.get("album") or {}
        images = album.get("images") or []
        artwork = images[1]["url"] if len(images) > 1 else (images[0]["url"] if images else "")
        artists = ", ".join(a.get("name", "") for a in item.get("artists", []) if a.get("name"))
        results.append(
            {
                "id": str(item.get("id", "")),
                "source": "Spotify",
                "title": item.get("name", "Untitled"),
                "artist": artists or "Unknown Artist",
                "album": album.get("name", ""),
                "genre": "",
                "bpm": None,
                "artworkUrl": artwork,
                "previewUrl": item.get("preview_url") or "",
                "trackUrl": item.get("external_urls", {}).get("spotify", ""),
                "durationMs": int(item.get("duration_ms", 0)),
                "releaseDate": album.get("release_date", "")[:10],
                "explicit": bool(item.get("explicit")),
            }
        )

    return {"source": "spotify", "query": clean_q, "results": results}


def search_catalog(query: str, source: str = "apple-music", limit: int = 6) -> Dict[str, Any]:
    """Dispatch reference track search to apple-music, deezer, or spotify."""
    if source == "deezer":
        return search_deezer(query, limit=limit)
    if source == "spotify":
        return search_spotify(query, limit=limit)
    return search_apple_music(query, limit=limit)
