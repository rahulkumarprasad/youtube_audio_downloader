import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import parse_qs, urlparse, urlunparse


VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
PLAYLIST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{2,}$")
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
GENERIC_PLAYLIST_IDS = {"RD", "RDMM", "WL", "LL", "LM", "FL"}

YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "www.music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
    "youtu.be",
    "www.youtu.be",
}

CHANNEL_TABS = {"videos", "shorts", "streams", "live", "playlists", "featured", "podcasts"}


@dataclass(frozen=True)
class YoutubeUrl:
    original: str
    canonical_url: str
    kind: str
    video_id: Optional[str] = None
    playlist_id: Optional[str] = None
    channel_id: Optional[str] = None
    channel_handle: Optional[str] = None
    is_mix: bool = False
    is_playlist_only: bool = False
    is_channel: bool = False

    @property
    def duplicate_key_single(self) -> str:
        if self.video_id:
            return f"video:{self.video_id}"
        return f"url:{self.canonical_url}"

    @property
    def duplicate_key_playlist(self) -> str:
        if self.playlist_id:
            if self.playlist_id in GENERIC_PLAYLIST_IDS and self.video_id:
                return f"playlist:{self.playlist_id}:{self.video_id}"
            return f"playlist:{self.playlist_id}"
        if self.channel_id:
            return f"channel:{self.channel_id}"
        if self.channel_handle:
            return f"channel:{self.channel_handle.lower()}"
        return f"url:{self.canonical_url}"


class InvalidYoutubeUrl(ValueError):
    pass


def _ensure_scheme(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise InvalidYoutubeUrl("Paste a YouTube URL.")
    if re.fullmatch(VIDEO_ID_RE, value):
        return f"https://www.youtube.com/watch?v={value}"
    if value.startswith("//"):
        return "https:" + value
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", value):
        return "https://" + value.lstrip("/")
    return value


def _host(parsed) -> str:
    return (parsed.hostname or "").lower().rstrip(".")


def _first(query: dict, key: str) -> Optional[str]:
    values = query.get(key) or []
    if not values:
        return None
    value = (values[0] or "").strip()
    return value or None


def _clean_video_id(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    candidate = value.strip()
    if VIDEO_ID_RE.fullmatch(candidate):
        return candidate
    return None


def _path_parts(path: str) -> list[str]:
    return [part for part in path.split("/") if part]


def parse_youtube_url(raw: str) -> YoutubeUrl:
    original = (raw or "").strip()
    normalized = _ensure_scheme(original)
    parsed = urlparse(normalized)
    host = _host(parsed)
    if host not in YOUTUBE_HOSTS:
        raise InvalidYoutubeUrl("Only YouTube links are supported.")

    query = parse_qs(parsed.query, keep_blank_values=False)
    parts = _path_parts(parsed.path)
    video_id = _clean_video_id(_first(query, "v"))
    playlist_id = _first(query, "list")
    if playlist_id and not PLAYLIST_ID_RE.fullmatch(playlist_id):
        playlist_id = None

    channel_id = None
    channel_handle = None
    kind = "unknown"

    if host in {"youtu.be", "www.youtu.be"}:
        if parts:
            video_id = _clean_video_id(parts[0]) or video_id
        kind = "video" if video_id else "unknown"
    elif parts:
        head = parts[0]
        if head in {"shorts", "embed", "live", "v", "e"} and len(parts) >= 2:
            video_id = _clean_video_id(parts[1]) or video_id
            kind = "video" if video_id else "unknown"
        elif head == "watch":
            kind = "video" if video_id else "unknown"
        elif head == "playlist":
            kind = "playlist"
        elif head == "clip" and len(parts) >= 2:
            kind = "clip"
        elif head.startswith("@"):
            channel_handle = head
            kind = "channel"
        elif head == "channel" and len(parts) >= 2:
            channel_id = parts[1]
            kind = "channel"
        elif head in {"c", "user"} and len(parts) >= 2:
            channel_handle = parts[1]
            kind = "channel"
        elif head in CHANNEL_TABS:
            kind = "channel"
        elif VIDEO_ID_RE.fullmatch(head) and len(parts) == 1:
            video_id = head
            kind = "video"

    if kind == "unknown" and video_id:
        kind = "video"
    if kind == "unknown" and playlist_id:
        kind = "playlist"

    is_mix = bool(playlist_id and (playlist_id in GENERIC_PLAYLIST_IDS or playlist_id.startswith(("RD", "UL"))))
    is_channel = kind == "channel"
    is_playlist_only = bool(playlist_id and not video_id and kind in {"playlist", "unknown"})

    if kind == "clip":
        canonical = urlunparse(("https", "www.youtube.com", parsed.path, "", parsed.query, ""))
    elif is_channel:
        canonical = _canonical_channel_url(channel_id, channel_handle, parts)
    elif is_playlist_only or (kind == "playlist" and playlist_id and not video_id):
        canonical = f"https://www.youtube.com/playlist?list={playlist_id}"
        kind = "playlist"
        is_playlist_only = True
    elif video_id and playlist_id:
        canonical = f"https://www.youtube.com/watch?v={video_id}&list={playlist_id}"
        kind = "mix" if is_mix else "video_in_playlist"
    elif video_id:
        canonical = f"https://www.youtube.com/watch?v={video_id}"
        kind = "video"
    elif playlist_id:
        canonical = f"https://www.youtube.com/playlist?list={playlist_id}"
        kind = "playlist"
        is_playlist_only = True
    else:
        raise InvalidYoutubeUrl("Could not find a YouTube video, playlist, or channel in that link.")

    return YoutubeUrl(
        original=original,
        canonical_url=canonical,
        kind=kind,
        video_id=video_id,
        playlist_id=playlist_id,
        channel_id=channel_id,
        channel_handle=channel_handle,
        is_mix=is_mix,
        is_playlist_only=is_playlist_only or kind == "playlist",
        is_channel=is_channel,
    )


def _canonical_channel_url(channel_id: Optional[str], channel_handle: Optional[str], parts: list[str]) -> str:
    tab = "videos"
    if parts and parts[-1] in CHANNEL_TABS:
        tab = "shorts" if parts[-1] == "shorts" else "videos" if parts[-1] != "streams" else "streams"
        if parts[-1] == "live":
            tab = "streams"
    if channel_id:
        return f"https://www.youtube.com/channel/{channel_id}/{tab}"
    if channel_handle:
        handle = channel_handle if channel_handle.startswith("@") else channel_handle
        if parts and parts[0] in {"c", "user"}:
            return f"https://www.youtube.com/{parts[0]}/{handle}/{tab}"
        if not handle.startswith("@") and parts and parts[0].startswith("@"):
            handle = parts[0]
        if handle.startswith("@"):
            return f"https://www.youtube.com/{handle}/{tab}"
        return f"https://www.youtube.com/@{handle}/{tab}"
    return "https://www.youtube.com/"


def resolve_download_target(parsed: YoutubeUrl, playlists: bool) -> dict:
    """Decide how a URL should be downloaded for the current checkbox state."""
    if parsed.kind == "clip":
        return {
            "mode": "single",
            "url": parsed.canonical_url,
            "duplicate_key": parsed.duplicate_key_single,
            "auto_playlist": False,
        }

    wants_collection = parsed.is_playlist_only or parsed.is_channel or (
        playlists and bool(parsed.playlist_id)
    )

    if parsed.is_channel and not playlists:
        raise InvalidYoutubeUrl("This is a channel link. Enable playlist downloads to fetch its videos.")

    if wants_collection:
        collection_url = parsed.canonical_url
        if parsed.playlist_id and parsed.video_id:
            collection_url = f"https://www.youtube.com/watch?v={parsed.video_id}&list={parsed.playlist_id}"
        elif parsed.playlist_id:
            collection_url = f"https://www.youtube.com/playlist?list={parsed.playlist_id}"
        return {
            "mode": "playlist",
            "url": collection_url,
            "duplicate_key": parsed.duplicate_key_playlist,
            "auto_playlist": parsed.is_playlist_only or parsed.is_channel,
        }

    if parsed.video_id:
        return {
            "mode": "single",
            "url": f"https://www.youtube.com/watch?v={parsed.video_id}",
            "duplicate_key": parsed.duplicate_key_single,
            "auto_playlist": False,
        }

    raise InvalidYoutubeUrl("Could not decide how to download that YouTube link.")
