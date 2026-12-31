"""Music platform connectors & Apple Music / iTunes catalog reference search.

Provides live, key-free Apple Music / iTunes catalog lookup for reference tracks
and reports connection status for Spotify, Apple Music, SoundCloud, YouTube Music,
and distributor release packaging ([untitled] / DistroKid / TuneCore).
"""

import json
import os
import urllib.parse
import urllib.request
from typing import Any, Dict, List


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
                "id": "spotify",
                "name": "Spotify",
                "connected": bool(os.getenv("SPOTIFY_CLIENT_ID") and os.getenv("SPOTIFY_CLIENT_SECRET")),
                "mode": "oauth-ready",
                "capabilities": ["catalog-search", "playlist-sync"],
                "envVars": ["SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET"],
                "note": "Set SPOTIFY_CLIENT_ID & SPOTIFY_CLIENT_SECRET in backend/.env to enable Spotify Web API sync. Distribution uses DistroKid/TuneCore export.",
            },
            {
                "id": "soundcloud",
                "name": "SoundCloud",
                "connected": bool(os.getenv("SOUNDCLOUD_CLIENT_ID")),
                "mode": "oauth-ready",
                "capabilities": ["track-upload", "stream-link"],
                "envVars": ["SOUNDCLOUD_CLIENT_ID"],
                "note": "Set SOUNDCLOUD_CLIENT_ID in backend/.env to enable direct SoundCloud OAuth integration.",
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


def search_apple_music(query: str, limit: int = 6) -> Dict[str, Any]:
    """Query the public Apple Music / iTunes Search API for reference songs."""
    clean_q = query.strip()
    if not clean_q:
        return {"source": "apple-music", "query": "", "results": []}

    limit = max(1, min(15, int(limit)))
    params = urllib.parse.urlencode({"term": clean_q, "entity": "song", "limit": limit})
    url = f"https://itunes.apple.com/search?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "CSMusicPlatform/2.0"})

    with urllib.request.urlopen(req, timeout=6) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    results: List[Dict[str, Any]] = []
    for item in raw.get("results", []):
        artwork = item.get("artworkUrl100", "")
        results.append(
            {
                "id": str(item.get("trackId", "")),
                "title": item.get("trackName", "Untitled"),
                "artist": item.get("artistName", "Unknown Artist"),
                "album": item.get("collectionName", ""),
                "genre": item.get("primaryGenreName", ""),
                "artworkUrl": artwork.replace("100x100bb", "300x300bb") if artwork else "",
                "previewUrl": item.get("previewUrl", ""),
                "trackUrl": item.get("trackViewUrl", ""),
                "durationMs": item.get("trackTimeMillis", 0),
                "releaseDate": (item.get("releaseDate") or "")[:10],
                "explicit": item.get("trackExplicitness") == "explicit",
            }
        )

    return {"source": "apple-music", "query": clean_q, "results": results}
