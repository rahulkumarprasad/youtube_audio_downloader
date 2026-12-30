import threading
import time
import urllib.error
import urllib.request

from yt_dlp import YoutubeDL

from downloader.audio_downloader import detect_js_runtimes
from youtube_urls import VIDEO_ID_RE

CACHE_TTL_SECONDS = 600
STREAM_TIMEOUT = 30
MIME_TYPES = {
    "m4a": "audio/mp4",
    "mp4": "audio/mp4",
    "mp3": "audio/mpeg",
    "webm": "audio/webm",
    "opus": "audio/ogg",
    "ogg": "audio/ogg",
    "aac": "audio/aac",
    "wav": "audio/wav",
}

_cache = {}
_lock = threading.Lock()


class PlaybackError(Exception):
    pass


def validate_video_id(video_id):
    value = (video_id or "").strip()
    if not VIDEO_ID_RE.fullmatch(value):
        raise ValueError("Invalid YouTube video id.")
    return value


def _mime_type(info):
    ext = (info.get("ext") or "").lower()
    acodec = (info.get("acodec") or "").lower()
    if ext in MIME_TYPES:
        return MIME_TYPES[ext]
    if "opus" in acodec:
        return "audio/webm"
    if "mp4a" in acodec or "aac" in acodec:
        return "audio/mp4"
    return "application/octet-stream"


def _extract_audio_stream(video_id):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "format": "bestaudio[protocol^=http][ext=webm]/bestaudio[protocol^=http][ext=m4a]/bestaudio[protocol^=http]/bestaudio/best",
        "noplaylist": True,
        "socket_timeout": 20,
        "remote_components": ["ejs:github"],
    }
    runtimes = detect_js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes

    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)

    if not info:
        raise PlaybackError("YouTube did not return playable audio.")
    if info.get("is_live") or info.get("live_status") in {"is_live", "is_upcoming"}:
        raise PlaybackError("Live streams cannot be played here.")

    stream_url = info.get("url")
    if not stream_url:
        requested = info.get("requested_formats") or []
        if requested:
            stream_url = requested[0].get("url")
            info = {**info, **requested[0]}
    if not stream_url:
        raise PlaybackError("No audio stream was found for this video.")

    return {
        "video_id": video_id,
        "title": info.get("title") or video_id,
        "url": stream_url,
        "headers": dict(info.get("http_headers") or {}),
        "mime": _mime_type(info),
        "ext": info.get("ext") or "",
        "expires": time.time() + CACHE_TTL_SECONDS,
    }


def resolve_audio_stream(video_id, force_refresh=False):
    video_id = validate_video_id(video_id)
    now = time.time()
    if not force_refresh:
        with _lock:
            cached = _cache.get(video_id)
            if cached and cached["expires"] > now:
                return cached

    stream = _extract_audio_stream(video_id)
    with _lock:
        _cache[video_id] = stream
    return stream


def clear_audio_stream(video_id):
    with _lock:
        _cache.pop(video_id, None)


def open_audio_stream(video_id, range_header=None):
    video_id = validate_video_id(video_id)
    last_error = None
    for force_refresh in (False, True):
        stream = resolve_audio_stream(video_id, force_refresh=force_refresh)
        headers = dict(stream.get("headers") or {})
        if range_header:
            headers["Range"] = range_header
        request = urllib.request.Request(stream["url"], headers=headers)
        try:
            upstream = urllib.request.urlopen(request, timeout=STREAM_TIMEOUT)
            return upstream, stream
        except urllib.error.HTTPError as exc:
            last_error = exc
            clear_audio_stream(video_id)
            if exc.code not in {403, 404, 410} or force_refresh:
                raise PlaybackError(f"YouTube refused the audio stream ({exc.code}).") from exc
        except urllib.error.URLError as exc:
            last_error = exc
            clear_audio_stream(video_id)
            if force_refresh:
                raise PlaybackError("Could not open the YouTube audio stream.") from exc
    raise PlaybackError("Could not open the YouTube audio stream.") from last_error
