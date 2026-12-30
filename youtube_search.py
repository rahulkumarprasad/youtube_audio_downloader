import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote_plus

from yt_dlp import YoutubeDL

from downloader.audio_downloader import detect_js_runtimes

DEFAULT_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 20
MAX_QUERY_LENGTH = 120
SONG_MIN_SECONDS = 45
SONG_MAX_SECONDS = 12 * 60
SEARCH_CACHE_TTL_SECONDS = 600
DURATION_WORKERS = 4
SONG_QUERY_HINTS = (
    "song",
    "songs",
    "audio",
    "lyric",
    "lyrics",
    "lyrical",
    "gaana",
    "gana",
    "गाना",
)
NON_SONG_TITLE = re.compile(
    r"("
    r"full movie|full film|trailer|teaser|interview|reaction|review|"
    r"explained|making of|behind the scenes|episode|web series|jukebox|"
    r"all songs|full album|podcast|"
    r"पूरी फिल्म|ट्रेलर"
    r")",
    re.IGNORECASE,
)

_search_cache = {}
_search_lock = threading.Lock()


def format_duration(seconds):
    if seconds in (None, ""):
        return ""
    try:
        total = int(seconds)
    except (TypeError, ValueError):
        return ""
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_views(count):
    if count in (None, ""):
        return ""
    try:
        value = int(count)
    except (TypeError, ValueError):
        return ""
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.1f}B views"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M views"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K views"
    return f"{value} views"


def _thumbnail_url(entry):
    thumbnails = entry.get("thumbnails") or []
    if thumbnails:
        best = thumbnails[-1] or {}
        if best.get("url"):
            return best["url"]
    video_id = entry.get("id")
    if video_id:
        return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    return ""


def song_search_query(query):
    cleaned = (query or "").strip()
    lowered = cleaned.lower()
    if any(hint in lowered for hint in SONG_QUERY_HINTS):
        return cleaned
    return f"{cleaned} song"


def _duration_seconds(entry):
    duration = entry.get("duration") if isinstance(entry, dict) else None
    if duration in (None, ""):
        return None
    try:
        return int(duration)
    except (TypeError, ValueError):
        return None


def looks_like_song(entry, require_duration=False):
    if not isinstance(entry, dict):
        return False
    video_id = str(entry.get("id") or "")
    if len(video_id) != 11:
        return False
    if entry.get("live_status") in {"is_live", "is_upcoming"}:
        return False
    title = str(entry.get("title") or "")
    if NON_SONG_TITLE.search(title):
        return False
    seconds = _duration_seconds(entry)
    if seconds is None:
        return not require_duration
    return SONG_MIN_SECONDS <= seconds <= SONG_MAX_SECONDS


def normalize_search_entry(entry):
    video_id = entry.get("id")
    if not video_id:
        return None
    url = entry.get("webpage_url") or entry.get("url") or f"https://www.youtube.com/watch?v={video_id}"
    if url and not str(url).startswith("http"):
        url = f"https://www.youtube.com/watch?v={video_id}"
    if "music.youtube.com" in str(url):
        url = f"https://www.youtube.com/watch?v={video_id}"
    return {
        "video_id": video_id,
        "title": entry.get("title") or video_id,
        "url": url,
        "channel": entry.get("channel") or entry.get("uploader") or "",
        "duration": entry.get("duration"),
        "duration_text": format_duration(entry.get("duration")),
        "view_count": entry.get("view_count"),
        "views_text": format_views(entry.get("view_count")),
        "thumbnail": _thumbnail_url(entry),
        "embed_url": f"https://www.youtube.com/embed/{video_id}",
    }


def _youtube_dl(extract_flat=True, noplaylist=False):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": extract_flat,
        "socket_timeout": 20,
        "remote_components": ["ejs:github"],
        "noplaylist": noplaylist,
    }
    runtimes = detect_js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes
    return YoutubeDL(opts)


def _extract_entries(source, playlist_end=None):
    ydl = _youtube_dl(extract_flat=True, noplaylist=False)
    if playlist_end:
        ydl.params["playlistend"] = playlist_end
    with ydl:
        info = ydl.extract_info(source, download=False)
    entries = []
    for entry in (info or {}).get("entries") or []:
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def _fetch_video_details(video_id):
    ydl = _youtube_dl(extract_flat=False, noplaylist=True)
    with ydl:
        info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
    if not isinstance(info, dict):
        return {}
    return {
        "duration": info.get("duration"),
        "live_status": info.get("live_status"),
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader"),
        "view_count": info.get("view_count"),
    }


def _enrich_missing_durations(entries):
    missing = [entry for entry in entries if _duration_seconds(entry) is None and entry.get("id")]
    if not missing:
        return entries

    details_by_id = {}
    workers = min(DURATION_WORKERS, len(missing))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(_fetch_video_details, entry.get("id")): entry.get("id")
            for entry in missing
        }
        for future in as_completed(futures):
            video_id = futures[future]
            try:
                details_by_id[video_id] = future.result() or {}
            except Exception:
                details_by_id[video_id] = {}

    enriched = []
    for entry in entries:
        details = details_by_id.get(entry.get("id"))
        if not details:
            enriched.append(entry)
            continue
        updated = dict(entry)
        for key in ("duration", "live_status", "title", "channel", "view_count"):
            if details.get(key) not in (None, ""):
                updated[key] = details[key]
        enriched.append(updated)
    return enriched


def _collect_song_results(entries, limit, seen):
    candidates = []
    for entry in entries:
        if looks_like_song(entry):
            candidates.append(entry)
    candidates = _enrich_missing_durations(candidates)

    results = []
    for entry in candidates:
        if not looks_like_song(entry, require_duration=False):
            continue
        seconds = _duration_seconds(entry)
        if seconds is not None and not (SONG_MIN_SECONDS <= seconds <= SONG_MAX_SECONDS):
            continue
        item = normalize_search_entry(entry)
        if not item or item["video_id"] in seen:
            continue
        seen.add(item["video_id"])
        results.append(item)
        if len(results) >= limit:
            break
    return results


def _cache_get(key):
    now = time.time()
    with _search_lock:
        cached = _search_cache.get(key)
        if cached and cached["expires"] > now:
            return [dict(item) for item in cached["results"]]
        if cached:
            _search_cache.pop(key, None)
    return None


def _cache_set(key, results):
    with _search_lock:
        _search_cache[key] = {
            "expires": time.time() + SEARCH_CACHE_TTL_SECONDS,
            "results": [dict(item) for item in results],
        }


def clear_search_cache():
    with _search_lock:
        _search_cache.clear()


def search_youtube(query, limit=DEFAULT_SEARCH_LIMIT):
    cleaned = (query or "").strip()
    if not cleaned:
        raise ValueError("Enter a search term.")
    if len(cleaned) > MAX_QUERY_LENGTH:
        raise ValueError(f"Search term must be {MAX_QUERY_LENGTH} characters or fewer.")
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = DEFAULT_SEARCH_LIMIT
    limit = max(1, min(limit, MAX_SEARCH_LIMIT))

    cache_key = (cleaned.casefold(), limit)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    fetch_count = min(MAX_SEARCH_LIMIT, max(limit * 2, limit + 5))
    seen = set()
    results = []

    song_query = song_search_query(cleaned)
    results.extend(_collect_song_results(
        _extract_entries(f"ytsearch{fetch_count}:{song_query}"),
        limit,
        seen,
    ))

    if len(results) < limit:
        fallbacks = []
        if song_query != cleaned:
            fallbacks.append(("search", f"ytsearch{fetch_count}:{cleaned}", None))
        fallbacks.append((
            "music",
            f"https://music.youtube.com/search?q={quote_plus(cleaned)}#songs",
            fetch_count,
        ))
        fetched = {}
        with ThreadPoolExecutor(max_workers=len(fallbacks)) as executor:
            futures = {
                executor.submit(_extract_entries, source, playlist_end): name
                for name, source, playlist_end in fallbacks
            }
            for future in as_completed(futures):
                name = futures[future]
                try:
                    fetched[name] = future.result()
                except Exception:
                    fetched[name] = []
        for name, _source, _end in fallbacks:
            if len(results) >= limit:
                break
            results.extend(_collect_song_results(
                fetched.get(name) or [],
                limit - len(results),
                seen,
            ))

    _cache_set(cache_key, results)
    return results
