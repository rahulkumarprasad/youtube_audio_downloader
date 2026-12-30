import logging
import os
import shutil
import socket
import zipfile
from datetime import datetime
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request, send_file

from config import DOWNLOAD_PATH, HOST, MAX_SONGS_DEFAULT, MAX_SONGS_LIMIT, PORT
from database import (
    delete_download_by_filename,
    delete_downloads_by_folder,
    delete_downloads_by_key,
    folder_exists_in_db,
    get_download_by_filename,
    get_downloads_by_key,
    get_zip_for_folder,
    init_db,
    insert_downloads,
    is_duplicate,
    list_downloads,
    list_downloads_by_folder,
    update_zip_for_folder,
)
from downloader.audio_downloader import AudioDownloader
from jobs import DownloadCancelled, JobManager
from local_library import clear_local_song_cache, count_local_songs, find_local_song, search_local_songs
from paths import ensure_download_dir, is_within_downloads, safe_join
from youtube_play import PlaybackError, open_audio_stream, resolve_audio_stream
from youtube_search import search_youtube
from youtube_urls import InvalidYoutubeUrl, parse_youtube_url, resolve_download_target

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

PAGE_SIZE_DEFAULT = 24
PAGE_SIZE_LIMIT = 60

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True
ensure_download_dir()
init_db()
jobs = JobManager()


def get_local_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def json_error(message, status=400, **extra):
    payload = {"status": "error", "message": message}
    payload.update(extra)
    return jsonify(payload), status


def parse_max_songs(raw_value):
    try:
        value = int(raw_value) if raw_value not in (None, "") else MAX_SONGS_DEFAULT
    except (TypeError, ValueError):
        raise ValueError("Maximum songs must be a number.")
    if value < 1 or value > MAX_SONGS_LIMIT:
        raise ValueError(f"Maximum songs must be between 1 and {MAX_SONGS_LIMIT}.")
    return value


def validate_cookie_file(cookie_file):
    if not cookie_file:
        return None
    path = os.path.abspath(cookie_file)
    if not os.path.isfile(path):
        raise ValueError("Cookie file was not found.")
    return path


def parse_created_at(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def path_mtime(path):
    try:
        return datetime.fromtimestamp(Path(path).stat().st_mtime)
    except OSError:
        return None


def item_download_time(item):
    filename = item.get("filename")
    if filename:
        full_path = safe_join(*[part for part in filename.replace("\\", "/").split("/") if part])
        mtime = path_mtime(full_path) if full_path else None
        if mtime:
            return mtime
    return parse_created_at(item.get("created_at")) or datetime.min


def folder_download_time(folder_name, videos):
    times = []
    folder_path = safe_join(folder_name)
    if folder_path and folder_path.is_dir():
        folder_mtime = path_mtime(folder_path)
        if folder_mtime:
            times.append(folder_mtime)
        for child in folder_path.iterdir():
            if child.is_file():
                child_mtime = path_mtime(child)
                if child_mtime:
                    times.append(child_mtime)
    if times:
        return max(times)
    created_times = [parse_created_at(video.get("created_at")) for video in videos]
    created_times = [value for value in created_times if value]
    return max(created_times) if created_times else datetime.min


def format_download_time(value):
    if not value or value == datetime.min:
        return ""
    return value.strftime("%Y-%m-%d %H:%M:%S")


def remove_download_artifacts(canonical_key):
    rows = get_downloads_by_key(canonical_key)
    folders = set()
    zip_files = set()
    for row in rows:
        filename = row.get("filename")
        folder = row.get("folder")
        zip_file = row.get("zip_file")
        if filename:
            full_path = safe_join(*filename.replace("\\", "/").split("/"))
            if full_path and full_path.is_file():
                full_path.unlink()
        if folder:
            folders.add(folder)
        if zip_file:
            zip_files.add(zip_file)
    for folder in folders:
        folder_path = safe_join(folder)
        if folder_path and folder_path.is_dir():
            shutil.rmtree(folder_path, ignore_errors=True)
        zip_path = AudioDownloader.get_zip_file_path(folder)
        if os.path.isfile(zip_path):
            os.remove(zip_path)
    for zip_file in zip_files:
        if zip_file and os.path.isfile(zip_file) and is_within_downloads(zip_file):
            os.remove(zip_file)
    delete_downloads_by_key(canonical_key)


def parse_page_args():
    try:
        page = int(request.args.get("page", 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(request.args.get("page_size", PAGE_SIZE_DEFAULT))
    except (TypeError, ValueError):
        page_size = PAGE_SIZE_DEFAULT
    page = max(1, page)
    page_size = max(1, min(page_size, PAGE_SIZE_LIMIT))
    return page, page_size


def paginate(items, page, page_size):
    total = len(items)
    pages = max(1, (total + page_size - 1) // page_size) if total else 1
    page = min(page, pages)
    start = (page - 1) * page_size
    return items[start:start + page_size], {
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": pages,
    }


def collect_library():
    rows = list_downloads()
    playlists = {}
    singles = []
    for row in rows:
        folder = row.get("folder")
        if folder:
            playlists.setdefault(folder, []).append(row)
        else:
            singles.append(row)

    if os.path.isdir(DOWNLOAD_PATH):
        for folder in os.listdir(DOWNLOAD_PATH):
            folder_path = safe_join(folder)
            if not folder_path or not folder_path.is_dir() or folder == "prepared_zip_files":
                continue
            known = {
                os.path.basename((item.get("filename") or "").replace("\\", "/"))
                for item in playlists.get(folder, [])
            }
            for name in sorted(os.listdir(folder_path)):
                if not name.lower().endswith(".mp3") or name in known:
                    continue
                playlists.setdefault(folder, []).append({
                    "title": os.path.splitext(name)[0].replace("_", " "),
                    "filename": f"{folder}/{name}",
                })

    playlist_items = []
    for folder_name, videos in playlists.items():
        downloaded_at = folder_download_time(folder_name, videos)
        ordered = sorted(videos, key=item_download_time, reverse=True)
        playlist_items.append({
            "name": folder_name,
            "count": len(ordered),
            "videos": ordered,
            "downloaded_at": format_download_time(downloaded_at),
            "sort_time": downloaded_at,
        })
    playlist_items.sort(key=lambda item: item["sort_time"], reverse=True)

    singles = sorted(singles, key=item_download_time, reverse=True)
    for single in singles:
        single["downloaded_at"] = format_download_time(item_download_time(single))
        single["filename"] = (single.get("filename") or "").replace("\\", "/")
    return playlist_items, singles


def song_payload(item, folder_name=None):
    filename = (item.get("filename") or "").replace("\\", "/")
    return {
        "title": item.get("title") or filename,
        "filename": filename,
        "folder": folder_name or item.get("folder"),
        "video_id": item.get("video_id") or "",
        "downloaded_at": item.get("downloaded_at") or format_download_time(item_download_time(item)),
        "stream_url": f"/file/{filename}",
    }


def invalidate_folder_zip(folder_name):
    zip_path = get_zip_for_folder(folder_name)
    if zip_path and os.path.isfile(zip_path) and is_within_downloads(zip_path):
        os.remove(zip_path)
    prepared = AudioDownloader.get_zip_file_path(folder_name)
    if os.path.isfile(prepared):
        os.remove(prepared)
    update_zip_for_folder(folder_name, None)


def delete_song_file(filename):
    relative = str(filename or "").replace("\\", "/").strip("/")
    if not relative or ".." in relative.split("/"):
        raise ValueError("Invalid song path.")
    full_path = safe_join(*[part for part in relative.split("/") if part])
    if full_path is None:
        raise ValueError("Invalid song path.")
    row = get_download_by_filename(relative)
    folder = (row or {}).get("folder")
    if not folder and "/" in relative:
        folder = relative.split("/", 1)[0]
    if full_path.is_file():
        full_path.unlink()
    delete_download_by_filename(relative)
    clear_local_song_cache()
    if folder:
        folder_path = safe_join(folder)
        remaining = []
        if folder_path and folder_path.is_dir():
            remaining = [name for name in os.listdir(folder_path) if name.lower().endswith(".mp3")]
        if not remaining:
            delete_downloads_by_folder(folder)
            if folder_path and folder_path.is_dir():
                shutil.rmtree(folder_path, ignore_errors=True)
            invalidate_folder_zip(folder)
        else:
            invalidate_folder_zip(folder)
    return True


def delete_playlist_folder(folder_name):
    folder_path = safe_join(folder_name)
    if folder_path is None or folder_name in {".", "..", "prepared_zip_files"}:
        raise ValueError("Invalid playlist folder.")
    rows = list_downloads_by_folder(folder_name)
    if folder_path.is_dir():
        shutil.rmtree(folder_path, ignore_errors=True)
    invalidate_folder_zip(folder_name)
    delete_downloads_by_folder(folder_name)
    clear_local_song_cache()
    keys = {row.get("canonical_key") for row in rows if row.get("canonical_key")}
    for key in keys:
        if not get_downloads_by_key(key):
            delete_downloads_by_key(key)
    return True


def save_download_results(target, folder_name, results, zip_file):
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    records = []
    for item in results:
        records.append({
            "title": item["title"],
            "filename": item["filename"],
            "url": target["canonical_url"],
            "canonical_key": target["duplicate_key"],
            "video_id": item.get("video_id"),
            "folder": folder_name,
            "zip_file": zip_file,
            "created_at": created_at,
        })
    insert_downloads(records)
    clear_local_song_cache()


def run_download_job(job_id, target, options):
    def progress_callback(value, message=None):
        fields = {"progress": value}
        if message:
            fields["message"] = message
        jobs.update(job_id, **fields)

    downloader = AudioDownloader(
        progress_callback=progress_callback,
        playlists=target["mode"] == "playlist",
        max_songs=options["max_songs"],
        use_cookies=options["use_cookies"],
        browser=options["browser"],
        cookie_file=options["cookie_file"],
        cancel_event=jobs.get_cancel_event(job_id),
    )
    try:
        folder_name, results, skipped = downloader.download(target["url"], mode=target["mode"])
    except DownloadCancelled as exc:
        if exc.results:
            save_download_results(target, exc.folder_name, exc.results, downloader.zip_file_path)
        jobs.update(
            job_id,
            status="cancelled",
            message="Download cancelled.",
            error="Download cancelled.",
            playlist=exc.folder_name,
            skipped=exc.skipped,
            finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        return

    if jobs.is_cancelled(job_id):
        if results:
            save_download_results(target, folder_name, results, downloader.zip_file_path)
        jobs.update(
            job_id,
            status="cancelled",
            message="Download cancelled.",
            error="Download cancelled.",
            playlist=folder_name,
            skipped=skipped,
            finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        return

    if not results:
        reason = skipped[0]["reason"] if skipped else "Download failed."
        jobs.update(
            job_id,
            status="failed",
            progress=100,
            message=reason,
            error=reason,
            skipped=skipped,
            finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        return

    save_download_results(target, folder_name, results, downloader.zip_file_path)
    jobs.update(
        job_id,
        status="completed",
        progress=100,
        message="Download complete",
        playlist=folder_name,
        skipped=skipped,
        finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )


@app.route("/")
def index():
    return render_template(
        "index.html",
        voice_help_hint="Home search plays from YouTube. Keep this screen on for voice commands. After the phone locks, unlock it and listening resumes.",
    )


@app.route("/search")
def search():
    query = request.args.get("q", "")
    limit = request.args.get("limit", 10)
    try:
        results = search_youtube(query, limit=limit)
    except ValueError as exc:
        return json_error(str(exc), 400)
    except Exception as exc:
        logger.exception("YouTube search failed")
        return json_error(f"YouTube search failed: {exc}", 502)
    return jsonify({"status": "ok", "query": query.strip(), "results": results})


@app.route("/local-song")
def local_song():
    video_id = (request.args.get("video_id") or "").strip()
    query = (request.args.get("q") or "").strip()
    if not video_id and not query:
        return json_error("Provide a song name or video id.")
    song = find_local_song(video_id=video_id, query=query)
    if not song:
        return jsonify({"status": "ok", "found": False})
    return jsonify({"status": "ok", "found": True, **song})


@app.route("/local-songs")
def local_songs():
    query = (request.args.get("q") or "").strip()
    page, page_size = parse_page_args()
    offset = (page - 1) * page_size
    results = search_local_songs(query, limit=page_size, offset=offset)
    total = count_local_songs(query)
    pages = max(1, (total + page_size - 1) // page_size) if total else 1
    return jsonify({
        "status": "ok",
        "query": query,
        "results": results,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": pages,
    })


@app.route("/play-info/<video_id>")
def play_info(video_id):
    try:
        stream = resolve_audio_stream(video_id)
    except ValueError as exc:
        return json_error(str(exc), 400)
    except PlaybackError as exc:
        return json_error(str(exc), 502)
    except Exception as exc:
        logger.exception("YouTube playback lookup failed")
        return json_error(f"Could not load audio: {exc}", 502)
    return jsonify({
        "status": "ok",
        "video_id": stream["video_id"],
        "title": stream["title"],
        "mime": stream["mime"],
        "stream_url": f"/audio-stream/{stream['video_id']}",
        "source": "youtube",
    })


@app.route("/audio-stream/<video_id>")
def audio_stream(video_id):
    try:
        upstream, stream = open_audio_stream(video_id, request.headers.get("Range"))
    except ValueError as exc:
        return json_error(str(exc), 400)
    except PlaybackError as exc:
        return json_error(str(exc), 502)
    except Exception as exc:
        logger.exception("YouTube audio stream failed")
        return json_error(f"Could not play this video: {exc}", 502)

    def generate():
        try:
            while True:
                chunk = upstream.read(64 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            upstream.close()

    headers = {
        "Content-Type": upstream.headers.get("Content-Type") or stream["mime"],
        "Accept-Ranges": "bytes",
        "Cache-Control": "no-store",
    }
    for key in ("Content-Length", "Content-Range"):
        value = upstream.headers.get(key)
        if value:
            headers[key] = value
    return Response(generate(), status=getattr(upstream, "status", 200), headers=headers)


@app.route("/inspect")
def inspect_url():
    raw_url = request.args.get("url", "")
    try:
        parsed = parse_youtube_url(raw_url)
        suggested = parsed.is_playlist_only or parsed.is_channel or bool(parsed.playlist_id)
        return jsonify({
            "status": "ok",
            "kind": parsed.kind,
            "canonical_url": parsed.canonical_url,
            "video_id": parsed.video_id,
            "playlist_id": parsed.playlist_id,
            "suggest_playlist": suggested,
            "playlist_only": parsed.is_playlist_only,
            "channel": parsed.is_channel,
            "mix": parsed.is_mix,
        })
    except InvalidYoutubeUrl as exc:
        return json_error(str(exc), 400)


@app.route("/start", methods=["POST"])
def start():
    raw_url = (request.form.get("url") or "").strip()
    playlists = request.form.get("playlists") == "on"
    override = request.form.get("override") in ("true", "1", "on", "yes")
    use_cookies = request.form.get("use_cookies") == "on"
    browser = (request.form.get("browser") or "chrome").lower()

    try:
        max_songs = parse_max_songs(request.form.get("max_songs"))
        cookie_file = validate_cookie_file(request.form.get("cookie_file") or None)
        parsed = parse_youtube_url(raw_url)
        target = resolve_download_target(parsed, playlists=playlists)
    except (InvalidYoutubeUrl, ValueError) as exc:
        return json_error(str(exc), 400)

    target["canonical_url"] = parsed.canonical_url
    active = jobs.find_active_by_key(target["duplicate_key"])
    if active:
        return json_error("This link is already downloading.", 409, job_id=active["id"])

    if is_duplicate(target["duplicate_key"]) and not override:
        return jsonify({
            "status": "duplicate",
            "message": "This video or playlist has already been downloaded. Choose override to download again.",
        }), 409

    if is_duplicate(target["duplicate_key"]) and override:
        remove_download_artifacts(target["duplicate_key"])

    job_id = jobs.create_job({
        "url": raw_url,
        "canonical_url": parsed.canonical_url,
        "mode": target["mode"],
        "max_songs": max_songs,
        "duplicate_key": target["duplicate_key"],
    })
    jobs.submit(
        job_id,
        lambda current_job_id: run_download_job(
            current_job_id,
            target,
            {
                "max_songs": max_songs,
                "use_cookies": use_cookies,
                "browser": browser,
                "cookie_file": cookie_file,
            },
        ),
    )
    return jsonify({
        "status": "started",
        "job_id": job_id,
        "mode": target["mode"],
        "auto_playlist": target.get("auto_playlist", False),
        "canonical_url": parsed.canonical_url,
    }), 202


@app.route("/jobs/<job_id>")
def job_status(job_id):
    job = jobs.get(job_id)
    if not job:
        return json_error("Download job was not found.", 404)
    return jsonify(job)


@app.route("/jobs")
def list_jobs():
    if request.args.get("recent") == "1":
        return jsonify({"jobs": jobs.list_recent()})
    return jsonify({"jobs": jobs.list_active()})


@app.route("/jobs/<job_id>/cancel", methods=["POST"])
def cancel_job(job_id):
    job = jobs.cancel(job_id)
    if not job:
        return json_error("Download job was not found.", 404)
    return jsonify(job)


@app.route("/progress")
def get_progress():
    job_id = request.args.get("job_id")
    if job_id:
        job = jobs.get(job_id)
        if not job:
            return json_error("Download job was not found.", 404)
        return jsonify({"value": job.get("progress", 0), "status": job.get("status")})
    active = jobs.list_active()
    value = active[0]["progress"] if active else 0
    return jsonify({"value": value})


@app.route("/downloads")
def downloads():
    return render_template(
        "downloads.html",
        voice_help_hint="This page plays downloaded files. Keep this screen on for voice commands. After the phone locks, unlock it and listening resumes.",
    )


@app.route("/api/library")
def api_library():
    query = (request.args.get("q") or "").strip()
    page, page_size = parse_page_args()
    if query:
        offset = (page - 1) * page_size
        results = search_local_songs(query, limit=page_size, offset=offset)
        total = count_local_songs(query)
        pages = max(1, (total + page_size - 1) // page_size) if total else 1
        return jsonify({
            "status": "ok",
            "mode": "search",
            "query": query,
            "songs": results,
            "page": page,
            "page_size": page_size,
            "total": total,
            "pages": pages,
        })

    playlists, singles = collect_library()
    page_singles, paging = paginate(singles, page, page_size)
    return jsonify({
        "status": "ok",
        "mode": "browse",
        "playlists": [
            {
                "name": item["name"],
                "count": item["count"],
                "downloaded_at": item["downloaded_at"],
            }
            for item in playlists
        ],
        "singles": [song_payload(item) for item in page_singles],
        "recent": search_local_songs("", limit=page_size, offset=0),
        **paging,
        "playlist_count": len(playlists),
        "single_count": len(singles),
    })


@app.route("/api/library/playlist/<path:folder_name>")
def api_library_playlist(folder_name):
    playlists, _singles = collect_library()
    playlist = next((item for item in playlists if item["name"] == folder_name), None)
    if not playlist:
        return json_error("Playlist was not found.", 404)
    page, page_size = parse_page_args()
    videos, paging = paginate(playlist["videos"], page, page_size)
    return jsonify({
        "status": "ok",
        "name": playlist["name"],
        "downloaded_at": playlist["downloaded_at"],
        "songs": [song_payload(item, folder_name) for item in videos],
        **paging,
    })


@app.route("/api/library/song", methods=["DELETE", "POST"])
def api_delete_song():
    payload = request.get_json(silent=True) or {}
    filename = (payload.get("filename") or request.form.get("filename") or request.args.get("filename") or "").strip()
    if not filename:
        return json_error("Song filename is required.")
    try:
        delete_song_file(filename)
    except ValueError as exc:
        return json_error(str(exc), 400)
    except Exception as exc:
        logger.exception("Could not delete song")
        return json_error(f"Could not delete song: {exc}", 500)
    return jsonify({"status": "ok", "filename": filename.replace("\\", "/")})


@app.route("/api/library/playlist/<path:folder_name>", methods=["DELETE", "POST"])
def api_delete_playlist(folder_name):
    try:
        delete_playlist_folder(folder_name)
    except ValueError as exc:
        return json_error(str(exc), 400)
    except Exception as exc:
        logger.exception("Could not delete playlist")
        return json_error(f"Could not delete playlist: {exc}", 500)
    return jsonify({"status": "ok", "folder": folder_name})


@app.route("/active-downloads")
def active_downloads_page():
    return render_template("active_downloads.html", rows=jobs.list_active())


@app.route("/file/<path:filename>")
def file(filename):
    relative = filename.replace("\\", "/")
    full_path = safe_join(*[part for part in relative.split("/") if part])
    if full_path is None:
        return "Forbidden", 403
    if not full_path.is_file():
        return "Not found", 404
    as_attachment = request.args.get("download") == "1"
    return send_file(full_path, as_attachment=as_attachment)


@app.route("/download-playlist/<folder_name>")
def download_playlist(folder_name):
    folder_path = safe_join(folder_name)
    if folder_path is None or folder_name in {".", ".."}:
        return "Forbidden", 403
    if not folder_path.is_dir():
        return "Not found", 404
    if not folder_exists_in_db(folder_name):
        return "No files found for this playlist", 404

    zip_path = get_zip_for_folder(folder_name)
    if zip_path and os.path.isfile(zip_path) and is_within_downloads(zip_path):
        return send_file(zip_path, mimetype="application/zip", as_attachment=True, download_name=f"{folder_name}.zip")

    zip_path = AudioDownloader.get_zip_file_path(folder_name)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for name in os.listdir(folder_path):
            file_path = folder_path / name
            if file_path.is_file() and name.lower().endswith(".mp3"):
                zip_file.write(file_path, arcname=os.path.join(folder_name, name))
    update_zip_for_folder(folder_name, zip_path)
    return send_file(zip_path, mimetype="application/zip", as_attachment=True, download_name=f"{folder_name}.zip")


@app.route("/health")
def health():
    from downloader.audio_downloader import detect_js_runtimes

    ffmpeg_ok = shutil.which("ffmpeg") is not None
    js_runtimes = list(detect_js_runtimes())
    healthy = ffmpeg_ok and bool(js_runtimes)
    return jsonify({
        "status": "ok" if healthy else "degraded",
        "ffmpeg": ffmpeg_ok,
        "js_runtimes": js_runtimes,
    })


if __name__ == "__main__":
    init_db()
    jobs.mark_interrupted()
    local_ip = get_local_ip()
    logger.info("Server starting. Local IP: %s", local_ip)
    logger.info("Open http://%s:%s", local_ip, PORT)
    if os.environ.get("FLASK_DEBUG") == "1":
        app.run(host="127.0.0.1", port=PORT, debug=True)
    else:
        from waitress import serve
        serve(app, host=HOST, port=PORT)
