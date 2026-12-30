from yt_dlp import YoutubeDL

from downloader.audio_downloader import detect_js_runtimes

DEFAULT_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 20
MAX_QUERY_LENGTH = 120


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


def normalize_search_entry(entry):
    video_id = entry.get("id")
    if not video_id:
        return None
    url = entry.get("webpage_url") or entry.get("url") or f"https://www.youtube.com/watch?v={video_id}"
    if url and not str(url).startswith("http"):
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

    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": True,
        "socket_timeout": 20,
        "remote_components": ["ejs:github"],
    }
    runtimes = detect_js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes

    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limit}:{cleaned}", download=False)

    results = []
    for entry in (info or {}).get("entries") or []:
        if not isinstance(entry, dict):
            continue
        item = normalize_search_entry(entry)
        if item:
            results.append(item)
    return results
