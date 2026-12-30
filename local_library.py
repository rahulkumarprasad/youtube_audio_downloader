import os
import re
import unicodedata
from pathlib import Path

from database import list_downloads
from paths import download_root, safe_join

VIDEO_ID_RE = re.compile(r"^([A-Za-z0-9_-]{11})(?:$|[\s._-])")
AUDIO_SUFFIXES = {".mp3", ".m4a", ".webm", ".ogg", ".opus", ".wav"}


def normalize_text(value):
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = text.replace("_", " ").replace("-", " ")
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _relative_filename(path):
    return path.resolve().relative_to(download_root()).as_posix()


def _video_id_from_name(name):
    match = VIDEO_ID_RE.match(Path(name).stem)
    return match.group(1) if match else ""


def _song_record(title, filename, video_id=""):
    relative = str(filename or "").replace("\\", "/")
    path = safe_join(*[part for part in relative.split("/") if part]) if relative else None
    if path is None or not path.is_file():
        return None
    resolved_id = video_id or _video_id_from_name(path.name)
    display_title = title or path.stem.replace("_", " ")
    return {
        "title": display_title,
        "filename": relative,
        "video_id": resolved_id,
        "stream_url": f"/file/{relative}",
        "source": "local",
    }


def list_local_songs():
    songs = []
    seen = set()

    for row in list_downloads():
        record = _song_record(row.get("title"), row.get("filename"), row.get("video_id") or "")
        if not record or record["filename"] in seen:
            continue
        seen.add(record["filename"])
        songs.append(record)

    root = download_root()
    if not root.is_dir():
        return songs

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name != "prepared_zip_files"]
        for name in filenames:
            path = Path(dirpath) / name
            if path.suffix.lower() not in AUDIO_SUFFIXES:
                continue
            relative = _relative_filename(path)
            if relative in seen:
                continue
            record = _song_record(path.stem.replace("_", " "), relative)
            if not record:
                continue
            seen.add(relative)
            songs.append(record)
    return songs


def _score_query(song, query):
    needle = normalize_text(query)
    if not needle:
        return 0
    haystack = normalize_text(f"{song.get('title', '')} {song.get('filename', '')} {song.get('video_id', '')}")
    if needle == normalize_text(song.get("title")):
        return 100
    if needle in haystack:
        return 80
    tokens = needle.split()
    if tokens and all(token in haystack for token in tokens):
        return 60
    return 0


def find_local_song(video_id="", query=""):
    songs = list_local_songs()
    wanted_id = str(video_id or "").strip()
    if wanted_id:
        for song in songs:
            if song.get("video_id") == wanted_id:
                return song
        for song in songs:
            if Path(song["filename"]).name.startswith(f"{wanted_id} - ") or Path(song["filename"]).stem == wanted_id:
                return song

    cleaned = str(query or "").strip()
    if not cleaned:
        return None

    ranked = []
    for song in songs:
        score = _score_query(song, cleaned)
        if score:
            ranked.append((score, len(normalize_text(song.get("title"))), song))
    if not ranked:
        return None
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return ranked[0][2]


def search_local_songs(query, limit=20):
    cleaned = str(query or "").strip()
    songs = list_local_songs()
    if not cleaned:
        return songs[:limit]
    ranked = []
    for song in songs:
        score = _score_query(song, cleaned)
        if score:
            ranked.append((score, song))
    ranked.sort(key=lambda item: -item[0])
    return [song for _, song in ranked[:limit]]
