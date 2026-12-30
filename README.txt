YouTube Audio Downloader
=======================

What this project is
- A Flask web app that downloads audio from YouTube with yt-dlp.
- Accepts watch, youtu.be, Shorts, embed, live, Music, Mix, playlist, and channel links.
- Stores one database row per downloaded file and serves files from downloads/.

Key files
- app.py — Flask server, validation, and background jobs
- youtube_urls.py — URL parsing and duplicate keys
- youtube_search.py — real YouTube search with song filtering and result cache
- youtube_play.py — in-app audio playback
- downloader/audio_downloader.py — download logic
- database.py — SQLite schema and migration
- jobs.py — persisted job tracking and cancel
- templates/*.html, static/progress.js — frontend
- run.bat / run.sh — production start scripts

Prerequisites
- Python 3.8+
- ffmpeg on PATH
- Deno or Node.js 22+ on PATH (required by yt-dlp for YouTube)
- Virtual environment recommended

Install
- Windows:
  python -m venv .\.venv
  .\.venv\Scripts\activate
  pip install -r requirements.txt

- macOS / Linux:
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt

How to start
- Recommended:
  Windows: run.bat
  macOS / Linux: ./run.sh
- Direct:
  python app.py
- Debug server:
  set FLASK_DEBUG=1
  python app.py

How to use
1. Open http://localhost:5000
2. Search for a song, then Play a result to hear it in the bottom player, or Download it.
   Search returns songs only: movies, trailers, and other long non-song videos are filtered out.
   Tap Voice control, allow the microphone, then say "Voice control on". The status line shows what was heard.
   Say "Voice control off" to stop taking song commands. Tap Commands on or Commands off to override those spoken commands.
   On a phone, open the HTTPS tunnel in Chrome, tap Voice control, and allow the microphone.
   After commands are on, you can say a song name, Search [song], Play, Play 2, Next, Previous, Stop, Interrupt, or Resume. Hindi commands such as रोको and अगला also work.
   Home search plays from YouTube. Downloaded files play only on the Downloads page.
   Choose English or Hindi for voice recognition. The player can shuffle, repeat, and remember volume.
   While a song is playing, speaking lowers the volume so Stop and Interrupt can be heard.
   On the Downloads page you can search downloaded songs, page through the library, delete songs or playlists, use the same voice commands, and play local files.
   Active downloads can be cancelled. Job status is kept if the server restarts.
   Keep the phone screen on for voice commands. A locked phone stops the microphone; unlock the page and listening resumes.
3. Paste a YouTube URL.
4. Enable playlist mode for Mix, playlist, or channel collections.
   Playlist-only and channel links switch to playlist mode automatically.
5. Watch live progress, then open /downloads.

Supported links
- https://www.youtube.com/watch?v=VIDEO_ID
- https://youtu.be/VIDEO_ID
- https://www.youtube.com/shorts/VIDEO_ID
- https://www.youtube.com/embed/VIDEO_ID
- https://www.youtube.com/live/VIDEO_ID
- https://music.youtube.com/watch?v=VIDEO_ID
- https://www.youtube.com/playlist?list=PLAYLIST_ID
- https://www.youtube.com/watch?v=VIDEO_ID&list=PLAYLIST_ID
- Mix / radio links with list=RD...
- Channel links such as https://www.youtube.com/@channel/videos

Useful endpoints
- /search?q=...
- /play-info/<video_id>
- /audio-stream/<video_id>
- /downloads
- /api/library
- /active-downloads
- /jobs/<job_id>
- /jobs/<job_id>/cancel
- /file/<path:filename>
- /download-playlist/<folder_name>
- /health

Troubleshooting
- Install ffmpeg and keep it on PATH.
- Install Deno or Node.js 22+ so yt-dlp can solve YouTube JavaScript challenges.
- If YouTube returns HTTP 403, update yt-dlp: pip install -U yt-dlp
- Age-restricted videos may need browser cookies or a cookies.txt file.
- Live streams are skipped.

License
- No license specified — treat as private project.
