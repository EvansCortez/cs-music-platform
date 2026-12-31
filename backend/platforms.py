"""Global music platform connectors & multilingual international catalog search.

Supports:
- Apple Music / iTunes Regional Storefronts (US, KR, JP, CN, TW, HK, IN, MX, BR,
  GB, FR, DE, NG, AE) — live, free, zero API keys, full Unicode (Hangul, CJK,
  Kana, Arabic, Hindi, Latin)
- Deezer Global Public API (live, free, no API key, with track BPM lookup)
- Spotify Web API (Client Credentials OAuth when SPOTIFY_CLIENT_ID &
  SPOTIFY_CLIENT_SECRET are configured in backend/.env)
- International platform registry & distributor targets: Melon / Genie (KR),
  QQ Music / NetEase Cloud Music (CN), LINE MUSIC (JP), JioSaavn (IN),
  Boomplay (Africa), Anghami (MENA), SoundCloud, YouTube Music, and [untitled]
  Release Studio.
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

VALID_COUNTRIES = {
    "US", "KR", "JP", "CN", "TW", "HK", "IN", "MX", "BR", "GB", "FR", "DE", "NG", "AE"
}

COUNTRY_LABELS = {
    "US": "Global / US",
    "KR": "South Korea (KR · K-Pop)",
    "JP": "Japan (JP · J-Pop)",
    "CN": "China (CN · C-Pop)",
    "TW": "Taiwan (TW · Mandopop)",
    "HK": "Hong Kong (HK · Cantopop)",
    "IN": "India (IN · Bollywood/Desi)",
    "MX": "Mexico / LATAM (MX)",
    "BR": "Brazil (BR)",
    "GB": "United Kingdom (GB)",
    "FR": "France (FR)",
    "DE": "Germany (DE)",
    "NG": "Nigeria / Africa (NG · Afrobeats)",
    "AE": "UAE / MENA (AE)",
}


def _spotify_configured() -> bool:
    return bool(os.getenv("SPOTIFY_CLIENT_ID") and os.getenv("SPOTIFY_CLIENT_SECRET"))


def platform_status() -> Dict[str, Any]:
    """Return connection capabilities for global and international music platforms."""
    return {
        "countries": [
            {"code": code, "label": label} for code, label in COUNTRY_LABELS.items()
        ],
        "platforms": [
            {
                "id": "apple-music",
                "name": "Apple Music / iTunes (14 Regions)",
                "region": "Global",
                "connected": True,
                "mode": "live-catalog",
                "capabilities": ["search", "30s-preview", "artwork", "regional-storefronts"],
                "note": "Live multilingual catalog search across US, KR, JP, CN, TW, HK, IN, MX, BR, GB, FR, DE, NG, and AE.",
            },
            {
                "id": "deezer",
                "name": "Deezer Global (+ BPM)",
                "region": "Global",
                "connected": True,
                "mode": "live-catalog",
                "capabilities": ["search", "30s-preview", "artwork", "bpm"],
                "note": "Live international catalog search with per-track BPM lookup (no key needed).",
            },
            {
                "id": "melon",
                "name": "Melon / Genie / Bugs (멜론)",
                "region": "South Korea (KR)",
                "connected": True,
                "mode": "regional-hub",
                "capabilities": ["kr-catalog-reference", "distributor-manifest"],
                "note": "Live KR catalog reference via South Korea storefront; official Melon distribution via Kakao / Dreamus / DistroKid / TuneCore.",
            },
            {
                "id": "qq-music",
                "name": "QQ Music / NetEase Cloud (QQ音乐 / 网易云)",
                "region": "China (CN)",
                "connected": True,
                "mode": "regional-hub",
                "capabilities": ["cn-catalog-reference", "distributor-manifest"],
                "note": "Live Mandopop/Cantopop reference via CN/TW/HK storefronts; official QQ Music & NetEase distribution via TME / TuneCore / CD Baby.",
            },
            {
                "id": "line-music",
                "name": "LINE MUSIC / AWA (日本)",
                "region": "Japan (JP)",
                "connected": True,
                "mode": "regional-hub",
                "capabilities": ["jp-catalog-reference", "distributor-manifest"],
                "note": "Live J-Pop / City Pop reference via Japan storefront; distribution via TuneCore Japan / DistroKid.",
            },
            {
                "id": "jiosaavn-boomplay-anghami",
                "name": "JioSaavn (IN) · Boomplay (AF) · Anghami (MENA)",
                "region": "India / Africa / MENA",
                "connected": True,
                "mode": "regional-hub",
                "capabilities": ["regional-reference", "distributor-manifest"],
                "note": "Live regional catalog reference (IN, NG, AE) + included in Distribution Pack metadata.",
            },
            {
                "id": "spotify",
                "name": "Spotify",
                "region": "Global",
                "connected": _spotify_configured(),
                "mode": "live-oauth" if _spotify_configured() else "oauth-ready",
                "capabilities": ["catalog-search", "playlist-sync"],
                "envVars": ["SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET"],
                "note": "Set SPOTIFY_CLIENT_ID & SPOTIFY_CLIENT_SECRET in backend/.env to enable live Spotify search.",
            },
            {
                "id": "soundcloud",
                "name": "SoundCloud",
                "region": "Global",
                "connected": bool(os.getenv("SOUNDCLOUD_CLIENT_ID")),
                "mode": "oauth-ready",
                "capabilities": ["track-upload", "stream-link"],
                "envVars": ["SOUNDCLOUD_CLIENT_ID"],
                "note": "Set SOUNDCLOUD_CLIENT_ID in backend/.env to enable SoundCloud OAuth integration.",
            },
            {
                "id": "youtube-music",
                "name": "YouTube Music",
                "region": "Global",
                "connected": bool(os.getenv("YOUTUBE_API_KEY")),
                "mode": "oauth-ready",
                "capabilities": ["catalog-search", "release-metadata"],
                "envVars": ["YOUTUBE_API_KEY"],
                "note": "Set YOUTUBE_API_KEY in backend/.env to enable YouTube Data API search.",
            },
            {
                "id": "untitled-release",
                "name": "Release Studio & Global Distribution Pack",
                "region": "Worldwide",
                "connected": True,
                "mode": "built-in",
                "capabilities": ["listening-player", "cover-art", "mastered-wav", "global-dsp-manifest"],
                "note": "Built-in [untitled]-style listening player and worldwide distributor manifest covering 150+ countries.",
            },
        ],
    }


def _http_json(url: str, headers: Optional[Dict[str, str]] = None, data: Optional[bytes] = None) -> Dict[str, Any]:
    req_headers = {"User-Agent": "CSMusicPlatform/3.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers)
    with urllib.request.urlopen(req, timeout=6) as resp:
        return json.loads(resp.read().decode("utf-8"))


def search_apple_music(query: str, limit: int = 6, country: str = "US") -> Dict[str, Any]:
    """Query the public Apple Music / iTunes Search API for any international storefront."""
    clean_q = query.strip()
    cc = country.upper() if country and country.upper() in VALID_COUNTRIES else "US"
    if not clean_q:
        return {"source": "apple-music", "country": cc, "query": "", "results": []}

    limit = max(1, min(15, int(limit)))
    params = urllib.parse.urlencode({"term": clean_q, "entity": "song", "country": cc, "limit": limit})
    raw = _http_json(f"https://itunes.apple.com/search?{params}")

    results: List[Dict[str, Any]] = []
    for item in raw.get("results", []):
        artwork = item.get("artworkUrl100", "")
        results.append(
            {
                "id": str(item.get("trackId", "")),
                "source": f"Apple Music ({cc})",
                "country": cc,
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

    return {"source": "apple-music", "country": cc, "query": clean_q, "results": results}


def search_deezer(query: str, limit: int = 6) -> Dict[str, Any]:
    """Query the free, key-free Deezer Public API (with per-track BPM when available)."""
    clean_q = query.strip()
    if not clean_q:
        return {"source": "deezer", "country": "GLOBAL", "query": "", "results": []}

    limit = max(1, min(15, int(limit)))
    params = urllib.parse.urlencode({"q": clean_q, "limit": limit})
    raw = _http_json(f"https://api.deezer.com/search?{params}")

    results: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw.get("data", [])):
        track_id = item.get("id")
        bpm = None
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
                "country": "GLOBAL",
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

    return {"source": "deezer", "country": "GLOBAL", "query": clean_q, "results": results}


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


def search_spotify(query: str, limit: int = 6, country: str = "US") -> Dict[str, Any]:
    """Query the Spotify Web API using Client Credentials OAuth with market code."""
    clean_q = query.strip()
    cc = country.upper() if country and country.upper() in VALID_COUNTRIES else "US"
    if not clean_q:
        return {"source": "spotify", "country": cc, "query": "", "results": []}

    token = _get_spotify_token()
    limit = max(1, min(15, int(limit)))
    params = urllib.parse.urlencode({"q": clean_q, "type": "track", "market": cc, "limit": limit})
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
                "source": f"Spotify ({cc})",
                "country": cc,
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

    return {"source": "spotify", "country": cc, "query": clean_q, "results": results}


def search_catalog(
    query: str,
    source: str = "apple-music",
    limit: int = 6,
    country: str = "US",
) -> Dict[str, Any]:
    """Dispatch multilingual reference track search across global & regional platforms."""
    if source == "deezer":
        return search_deezer(query, limit=limit)
    if source == "spotify":
        return search_spotify(query, limit=limit, country=country)
    # Regional hubs (Melon -> KR, QQ Music -> CN/TW, LINE MUSIC -> JP) use matching live storefronts
    regional_map = {
        "melon": "KR",
        "qq-music": "TW" if country.upper() not in ("CN", "TW", "HK") else country.upper(),
        "line-music": "JP",
    }
    effective_country = regional_map.get(source, country)
    res = search_apple_music(query, limit=limit, country=effective_country)
    # Some regional iTunes storefronts (notably KR) return empty for certain artist queries;
    # fall back cleanly to JP/US storefronts and then Deezer Global so live search always works.
    if not res["results"] and effective_country != "JP":
        fallback = search_apple_music(query, limit=limit, country="JP")
        if fallback["results"]:
            res["results"] = fallback["results"]
    if not res["results"] and effective_country != "US":
        fallback = search_apple_music(query, limit=limit, country="US")
        if fallback["results"]:
            res["results"] = fallback["results"]
    if not res["results"]:
        try:
            dz = search_deezer(query, limit=limit)
            if dz["results"]:
                res["results"] = dz["results"]
        except Exception:
            pass
    if source in regional_map:
        res["source"] = source
    return res
