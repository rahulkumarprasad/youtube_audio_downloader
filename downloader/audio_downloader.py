import logging
import os
import re
import shutil
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed

from yt_dlp import YoutubeDL

from config import AUDIO_FORMAT, DOWNLOAD_PATH, MAX_CONCURRENT_DOWNLOADS, QUALITY
from jobs import DownloadCancelled
from paths import ensure_download_dir
from youtube_urls import VIDEO_ID_RE, parse_youtube_url

logger = logging.getLogger(__name__)

LIVE_STATUSES = {"is_live", "is_upcoming", "post_live"}
AUDIO_EXTENSIONS = (".mp3", ".m4a", ".webm", ".opus", ".mp4", ".aac", ".wav")
JS_RUNTIME_ORDER = ("deno", "node", "bun", "quickjs")


class YoutubeDLLogger:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def debug(self, message):
        if message.startswith("[debug] "):
            logger.debug(message)

    def info(self, message):
        logger.info(message)

    def warning(self, message):
        self.warnings.append(message)
        logger.warning(message)

    def error(self, message):
        self.errors.append(message)
        logger.error(message)


def detect_js_runtimes():
    runtimes = {}
    for name in JS_RUNTIME_ORDER:
        path = shutil.which(name)
        if path:
            runtimes[name] = {"path": path}
    return runtimes


class AudioDownloader:
    def __init__(
        self,
        progress_callback=None,
        playlists=False,
        max_songs=100,
        use_cookies=False,
        browser="chrome",
        cookie_file=None,
        cancel_event=None,
    ):
        self.progress_callback = progress_callback
        self.playlists = playlists
        self.max_songs = max(1, int(max_songs or 100))
        self.use_cookies = use_cookies
        self.browser = browser.lower() if browser else "chrome"
        self.cookie_file = cookie_file
        self.cancel_event = cancel_event or threading.Event()
        self._lock = threading.Lock()
        self._zip_lock = threading.Lock()
        self.zip_files_obj = None
        self.zip_file_path = None
        ensure_download_dir()
        logger.info("Initialized downloader playlists=%s cookies=%s browser=%s", playlists, use_cookies, self.browser)

    def set_zip_file_path(self, folder_name):
        self.zip_file_path = self.get_zip_file_path(folder_name)

    @staticmethod
    def get_zip_file_path(folder_name):
        zip_folder = os.path.join(DOWNLOAD_PATH, "prepared_zip_files")
        os.makedirs(zip_folder, exist_ok=True)
        return os.path.join(zip_folder, folder_name + ".zip")

    def close_zip_file(self):
        if self.zip_files_obj is not None:
            try:
                self.zip_files_obj.close()
            except Exception:
                logger.exception("Failed to close ZIP file")
            finally:
                self.zip_files_obj = None

    def prepare_zip_file_at_first(self, folder_name, file_path):
        with self._zip_lock:
            if self.zip_files_obj is None:
                zip_path = self.get_zip_file_path(folder_name)
                self.zip_files_obj = zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED)
                self.zip_file_path = zip_path
            self.zip_files_obj.write(file_path, os.path.relpath(file_path, DOWNLOAD_PATH))

    def _report(self, value, message=None):
        if self.progress_callback:
            self.progress_callback(max(0, min(100, int(value))), message)

    def _raise_if_cancelled(self):
        if self.cancel_event.is_set():
            raise DownloadCancelled("Download cancelled.")

    def _hook(self, data):
        self._raise_if_cancelled()
        if data.get("status") != "downloading" or self.playlists:
            return
        total = data.get("total_bytes") or data.get("total_bytes_estimate")
        downloaded = data.get("downloaded_bytes", 0)
        if total:
            self._report(downloaded / total * 100, "Downloading audio")

    @staticmethod
    def _sanitize_folder_name(title, unique_id=None):
        cleaned = re.sub(r"[^\w\-]+", "", title or "", flags=re.UNICODE).strip("-_")
        cleaned = cleaned[:48] or "Playlist"
        if unique_id:
            suffix = re.sub(r"[^\w\-]+", "", unique_id)[-10:]
            if suffix and suffix not in cleaned:
                cleaned = f"{cleaned}_{suffix}"
        return cleaned

    @staticmethod
    def _cookie_source_failed(error_text):
        msg = str(error_text).lower()
        return (
            "could not copy chrome cookie database" in msg
            or "could not access chrome cookie database" in msg
            or "could not copy firefox cookie database" in msg
            or "could not access firefox cookie database" in msg
            or "cookiesfrombrowser" in msg
            or ("cookie database" in msg and "could not" in msg)
        )

    def _auth_opts(self):
        auth_opts = {}
        if not self.use_cookies:
            return auth_opts
        if self.cookie_file and os.path.isfile(self.cookie_file):
            auth_opts["cookiefile"] = self.cookie_file
        elif self.browser in ("chrome", "firefox", "edge", "brave"):
            auth_opts["cookiesfrombrowser"] = (self.browser,)
        return auth_opts

    def _runtime_opts(self):
        runtimes = detect_js_runtimes()
        opts = {
            "remote_components": ["ejs:github"],
        }
        if runtimes:
            opts["js_runtimes"] = runtimes
        else:
            logger.warning("No JavaScript runtime found. Install Deno or Node 22+ for reliable YouTube downloads.")
        return opts

    def _base_opts(self, auth_opts, out_dir, playlist_mode, ydl_logger=None):
        return {
            "format": "bestaudio/best",
            "noplaylist": not playlist_mode,
            "outtmpl": os.path.join(out_dir, "%(id)s - %(title)s.%(ext)s"),
            "progress_hooks": [self._hook],
            "restrictfilenames": True,
            "ignoreerrors": False,
            "retries": 5,
            "fragment_retries": 5,
            "extractor_retries": 3,
            "socket_timeout": 20,
            "no_warnings": False,
            "quiet": True,
            "windowsfilenames": True,
            "logger": ydl_logger,
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": AUDIO_FORMAT,
                "preferredquality": QUALITY,
            }],
            **self._runtime_opts(),
            **auth_opts,
        }

    def _extract_info(self, url, auth_opts, playlist_mode):
        opts = {
            "quiet": True,
            "no_warnings": False,
            "socket_timeout": 20,
            "skip_download": True,
            "extract_flat": "in_playlist",
            "noplaylist": not playlist_mode,
            **self._runtime_opts(),
            **auth_opts,
        }
        with YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=False)

    def _extract_info_with_cookie_fallback(self, url, auth_opts, playlist_mode):
        try:
            return self._extract_info(url, auth_opts, playlist_mode), auth_opts
        except Exception as exc:
            if self.use_cookies and self._cookie_source_failed(exc):
                logger.warning("Cookie source failed; retrying without browser cookies")
                return self._extract_info(url, {}, playlist_mode), {}
            raise

    @staticmethod
    def _is_video_id(value):
        return bool(value and VIDEO_ID_RE.fullmatch(str(value)))

    def _entry_video_url(self, entry):
        video_id = entry.get("id")
        if self._is_video_id(video_id):
            return f"https://www.youtube.com/watch?v={video_id}", video_id
        for key in ("webpage_url", "url", "original_url"):
            candidate = entry.get(key)
            if not candidate:
                continue
            match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})", str(candidate))
            if match:
                video_id = match.group(1)
                return f"https://www.youtube.com/watch?v={video_id}", video_id
        return None, None

    def _collect_video_entries(self, info, auth_opts, depth=0):
        collected = []
        seen = set()
        entries = info.get("entries") if isinstance(info, dict) else None
        if not isinstance(entries, list):
            return collected

        for entry in entries:
            if len(collected) >= self.max_songs:
                break
            if not isinstance(entry, dict):
                continue

            video_url, video_id = self._entry_video_url(entry)
            if video_id and video_id not in seen:
                seen.add(video_id)
                collected.append({
                    "url": video_url,
                    "video_id": video_id,
                    "title": entry.get("title") or video_id,
                })
                continue

            nested_url = entry.get("webpage_url") or entry.get("url")
            nested_entries = entry.get("entries")
            if depth >= 1:
                continue
            nested_info = None
            if isinstance(nested_entries, list) and nested_entries:
                nested_info = entry
            elif nested_url:
                try:
                    nested_info, _ = self._extract_info_with_cookie_fallback(nested_url, auth_opts, True)
                except Exception as exc:
                    logger.warning("Skipping nested entry %s: %s", nested_url, exc)
                    continue
            if nested_info:
                for nested in self._collect_video_entries(nested_info, auth_opts, depth=depth + 1):
                    if nested["video_id"] in seen:
                        continue
                    seen.add(nested["video_id"])
                    collected.append(nested)
                    if len(collected) >= self.max_songs:
                        break
        return collected

    @staticmethod
    def _find_downloaded_file(out_dir, expected_path, video_id=None):
        if expected_path and os.path.exists(expected_path):
            return expected_path

        expected_name = os.path.basename(expected_path) if expected_path else ""
        expected_stem = os.path.splitext(expected_name)[0] if expected_name else ""
        candidates = []
        try:
            for filename in os.listdir(out_dir):
                full_path = os.path.join(out_dir, filename)
                if not os.path.isfile(full_path):
                    continue
                if not filename.lower().endswith(AUDIO_EXTENSIONS):
                    continue
                stem = os.path.splitext(filename)[0]
                if video_id and filename.startswith(f"{video_id} - "):
                    candidates.append(full_path)
                elif expected_stem and (stem == expected_stem or stem.startswith(expected_stem) or expected_stem.startswith(stem)):
                    candidates.append(full_path)
        except FileNotFoundError:
            return None
        if not candidates:
            return None
        mp3s = [path for path in candidates if path.lower().endswith(".mp3")]
        pool = mp3s or candidates
        return max(pool, key=os.path.getmtime)

    def _resolved_audio_path(self, info, ydl, out_dir):
        video_id = info.get("id")
        candidates = []
        for key in ("filepath", "_filename"):
            value = info.get(key)
            if value:
                candidates.append(value)
        for item in info.get("requested_downloads") or []:
            if isinstance(item, dict) and item.get("filepath"):
                candidates.append(item["filepath"])
        prepared = ydl.prepare_filename(info)
        candidates.append(os.path.splitext(prepared)[0] + f".{AUDIO_FORMAT}")
        candidates.append(prepared)

        for path in candidates:
            mp3_path = os.path.splitext(path)[0] + f".{AUDIO_FORMAT}"
            if os.path.exists(mp3_path):
                return mp3_path
            if os.path.exists(path) and path.lower().endswith(f".{AUDIO_FORMAT}"):
                return path
        return self._find_downloaded_file(out_dir, candidates[0] if candidates else None, video_id)

    @staticmethod
    def _live_skip_reason(info):
        live_status = (info or {}).get("live_status")
        if info and (info.get("is_live") or live_status in LIVE_STATUSES):
            return "Live or upcoming streams are skipped"
        return None

    def _download_single(self, video_url, out_dir, ydl_opts, playlist_name=None):
        ydl_logger = YoutubeDLLogger()
        single_opts = dict(ydl_opts)
        single_opts.update({
            "outtmpl": os.path.join(out_dir, "%(id)s - %(title)s.%(ext)s"),
            "noplaylist": True,
            "extract_flat": False,
            "ignoreerrors": False,
            "logger": ydl_logger,
        })
        try:
            self._raise_if_cancelled()
            with YoutubeDL(single_opts) as ydl_single:
                info_single = ydl_single.extract_info(video_url, download=False)
                if not isinstance(info_single, dict):
                    reason = ydl_logger.errors[-1] if ydl_logger.errors else "No metadata returned"
                    return {"skipped": True, "url": video_url, "reason": reason}
                skip_reason = self._live_skip_reason(info_single)
                if skip_reason:
                    return {"skipped": True, "url": video_url, "reason": skip_reason}
                info_single = ydl_single.extract_info(video_url, download=True)
                if not isinstance(info_single, dict):
                    reason = ydl_logger.errors[-1] if ydl_logger.errors else "No metadata returned"
                    return {"skipped": True, "url": video_url, "reason": reason}
                actual_path = self._resolved_audio_path(info_single, ydl_single, out_dir)
                if not actual_path:
                    reason = ydl_logger.errors[-1] if ydl_logger.errors else "File was not created"
                    return {"skipped": True, "url": video_url, "reason": reason}
                title = info_single.get("title") or "Unknown"
                video_id = info_single.get("id")
                if playlist_name:
                    self.prepare_zip_file_at_first(playlist_name, actual_path)
                    filename = os.path.join(playlist_name, os.path.basename(actual_path))
                else:
                    filename = os.path.basename(actual_path)
                return {
                    "skipped": False,
                    "title": title,
                    "filename": filename.replace("\\", "/"),
                    "video_id": video_id,
                    "url": video_url,
                }
        except DownloadCancelled:
            raise
        except Exception as exc:
            if self.cancel_event.is_set():
                raise DownloadCancelled("Download cancelled.") from exc
            logger.warning("Skipping %s: %s", video_url, exc)
            return {"skipped": True, "url": video_url, "reason": str(exc)}

    def download(self, url, mode="single"):
        playlist_mode = mode == "playlist"
        self.playlists = playlist_mode
        auth_opts = self._auth_opts()
        folder_name = None
        self._raise_if_cancelled()
        self._report(2, "Reading YouTube metadata")

        try:
            info, auth_opts = self._extract_info_with_cookie_fallback(url, auth_opts, playlist_mode)
        except Exception as exc:
            if playlist_mode:
                fallback = self._expand_unviewable_mix(url, {}, auth_opts)
                if self._has_playlist_entries(fallback):
                    return self._download_playlist(url, fallback, auth_opts)
            return None, [], [{"url": url, "reason": str(exc)}]

        if not isinstance(info, dict):
            return None, [], [{"url": url, "reason": "YouTube returned no metadata. Try cookies or update yt-dlp."}]

        if playlist_mode:
            info = self._expand_unviewable_mix(url, info, auth_opts)
            return self._download_playlist(url, info, auth_opts)

        skip_reason = self._live_skip_reason(info)
        if skip_reason:
            return None, [], [{"url": url, "reason": skip_reason}]

        out_dir = DOWNLOAD_PATH
        ydl_opts = self._base_opts(auth_opts, out_dir, playlist_mode=False)
        result = self._download_single(url, out_dir, ydl_opts)
        if not result or result.get("skipped"):
            reason = (result or {}).get("reason") or "Download failed"
            return None, [], [{"url": url, "reason": reason}]
        self._report(100, "Download complete")
        return None, [result], []

    @staticmethod
    def _has_playlist_entries(info):
        entries = info.get("entries") if isinstance(info, dict) else None
        return isinstance(entries, list) and len(entries) > 0

    def _expand_unviewable_mix(self, url, info, auth_opts):
        if self._has_playlist_entries(info):
            return info
        try:
            parsed = parse_youtube_url(url)
        except Exception:
            return info

        video_id = parsed.video_id
        if not video_id and self._is_video_id(info.get("id")):
            video_id = info.get("id")
        playlist_id = parsed.playlist_id or ""
        needs_radio_fallback = bool(
            video_id and (
                playlist_id in {"RD", "RDMM"}
                or playlist_id.startswith("RDMM")
            )
        )
        if not needs_radio_fallback:
            return info

        mix_url = f"https://www.youtube.com/watch?v={video_id}&list=RD{video_id}"
        logger.info("Mix %s was not extractable; falling back to %s", playlist_id or "RDMM", mix_url)
        self._report(4, "My Mix needs a signed-in session. Downloading the public radio mix for this video.")
        try:
            expanded, _ = self._extract_info_with_cookie_fallback(mix_url, auth_opts, True)
        except Exception as exc:
            logger.warning("Radio mix fallback failed: %s", exc)
            return info
        return expanded if isinstance(expanded, dict) else info

    def _download_playlist(self, url, info, auth_opts):
        unique_id = info.get("id") or info.get("playlist_id")
        folder_name = self._sanitize_folder_name(info.get("title") or "Playlist", unique_id)
        playlist_path = os.path.join(DOWNLOAD_PATH, folder_name)
        os.makedirs(playlist_path, exist_ok=True)

        entries = self._collect_video_entries(info, auth_opts)
        if not entries and self._is_video_id(info.get("id")):
            entries = [{
                "url": f"https://www.youtube.com/watch?v={info['id']}",
                "video_id": info["id"],
                "title": info.get("title") or info["id"],
            }]
        if not entries:
            return folder_name, [], [{"url": url, "reason": "No downloadable videos were found in that playlist or channel."}]

        ydl_opts = self._base_opts(auth_opts, playlist_path, playlist_mode=False)
        results = []
        skipped = []
        completed = 0
        total = len(entries)
        workers = min(MAX_CONCURRENT_DOWNLOADS, total)
        self._report(5, f"Downloading 0/{total}")

        try:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {
                    executor.submit(self._download_single, entry["url"], playlist_path, ydl_opts, folder_name): entry
                    for entry in entries
                }
                for future in as_completed(futures):
                    if self.cancel_event.is_set():
                        for pending in futures:
                            pending.cancel()
                        raise DownloadCancelled(
                            "Download cancelled.",
                            results=results,
                            skipped=skipped,
                            folder_name=folder_name,
                        )
                    entry = futures[future]
                    try:
                        result = future.result()
                    except DownloadCancelled:
                        for pending in futures:
                            pending.cancel()
                        raise DownloadCancelled(
                            "Download cancelled.",
                            results=results,
                            skipped=skipped,
                            folder_name=folder_name,
                        )
                    except Exception as exc:
                        result = {"skipped": True, "url": entry["url"], "reason": str(exc)}
                    if result and not result.get("skipped"):
                        results.append(result)
                    else:
                        skipped.append({
                            "url": (result or {}).get("url") or entry["url"],
                            "reason": (result or {}).get("reason") or "Unknown error",
                        })
                    with self._lock:
                        completed += 1
                        self._report(completed / total * 100, f"Downloading {completed}/{total}")
        finally:
            self.set_zip_file_path(folder_name)
            self.close_zip_file()

        if self.cancel_event.is_set():
            raise DownloadCancelled(
                "Download cancelled.",
                results=results,
                skipped=skipped,
                folder_name=folder_name,
            )
        if not results:
            return folder_name, [], skipped or [{"url": url, "reason": "Every playlist item failed to download."}]
        self._report(100, "Playlist download complete")
        return folder_name, results, skipped
