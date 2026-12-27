import sqlite3
from datetime import datetime

from config import DB_NAME
from youtube_urls import InvalidYoutubeUrl, parse_youtube_url, resolve_download_target


def get_db():
    con = sqlite3.connect(DB_NAME, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def _table_sql(cur):
    cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='downloads'")
    row = cur.fetchone()
    return row[0] if row else None


def _columns(cur):
    cur.execute("PRAGMA table_info(downloads)")
    return {row[1] for row in cur.fetchall()}


def _create_downloads_table(cur):
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS downloads(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            filename TEXT,
            url TEXT,
            canonical_key TEXT,
            video_id TEXT,
            folder TEXT,
            zip_file TEXT,
            created_at TEXT
        )
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_downloads_canonical_key ON downloads(canonical_key)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_downloads_video_id ON downloads(video_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_downloads_folder ON downloads(folder)")


def _canonical_key_for_legacy_url(url, folder):
    if not url:
        return None
    try:
        parsed = parse_youtube_url(url)
        playlists = bool(folder and folder != "downloads")
        target = resolve_download_target(parsed, playlists=playlists or parsed.is_playlist_only)
        return target["duplicate_key"]
    except (InvalidYoutubeUrl, Exception):
        return f"url:{url.strip()}"


def _migrate_legacy_table(con, cur):
    columns = _columns(cur)
    table_sql = _table_sql(cur) or ""
    needs_rebuild = "UNIQUE" in table_sql.upper() or "canonical_key" not in columns or "video_id" not in columns

    if "zip_file" not in columns:
        cur.execute("ALTER TABLE downloads ADD COLUMN zip_file TEXT DEFAULT NULL")
        columns.add("zip_file")
    if "canonical_key" not in columns:
        cur.execute("ALTER TABLE downloads ADD COLUMN canonical_key TEXT")
        columns.add("canonical_key")
    if "video_id" not in columns:
        cur.execute("ALTER TABLE downloads ADD COLUMN video_id TEXT")
        columns.add("video_id")
    if "created_at" not in columns:
        cur.execute("ALTER TABLE downloads ADD COLUMN created_at TEXT")
        columns.add("created_at")

    cur.execute("SELECT id, title, filename, url, folder, zip_file, canonical_key, video_id, created_at FROM downloads")
    rows = cur.fetchall()
    for row in rows:
        folder = row["folder"]
        if folder in ("", "downloads"):
            folder = None
        canonical_key = row["canonical_key"] or _canonical_key_for_legacy_url(row["url"], row["folder"])
        video_id = row["video_id"]
        if not video_id and row["url"]:
            try:
                video_id = parse_youtube_url(row["url"]).video_id
            except InvalidYoutubeUrl:
                video_id = None
        created_at = row["created_at"] or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            """
            UPDATE downloads
            SET folder=?, canonical_key=?, video_id=?, created_at=?
            WHERE id=?
            """,
            (folder, canonical_key, video_id, created_at, row["id"]),
        )

    if not needs_rebuild:
        con.commit()
        return

    cur.execute("ALTER TABLE downloads RENAME TO downloads_legacy")
    _create_downloads_table(cur)
    cur.execute(
        """
        INSERT INTO downloads(id, title, filename, url, canonical_key, video_id, folder, zip_file, created_at)
        SELECT id, title, filename, url, canonical_key, video_id, folder, zip_file, created_at
        FROM downloads_legacy
        """
    )
    cur.execute("DROP TABLE downloads_legacy")
    con.commit()


def init_db():
    con = get_db()
    cur = con.cursor()
    table_sql = _table_sql(cur)
    if not table_sql:
        _create_downloads_table(cur)
        con.commit()
        con.close()
        return
    _migrate_legacy_table(con, cur)
    con.close()


def is_duplicate(canonical_key):
    if not canonical_key:
        return False
    con = get_db()
    cur = con.cursor()
    cur.execute("SELECT id FROM downloads WHERE canonical_key=? LIMIT 1", (canonical_key,))
    result = cur.fetchone()
    con.close()
    return result is not None


def get_downloads_by_key(canonical_key):
    con = get_db()
    cur = con.cursor()
    cur.execute(
        "SELECT id, title, filename, url, canonical_key, video_id, folder, zip_file FROM downloads WHERE canonical_key=?",
        (canonical_key,),
    )
    rows = [dict(row) for row in cur.fetchall()]
    con.close()
    return rows


def delete_downloads_by_key(canonical_key):
    con = get_db()
    cur = con.cursor()
    cur.execute("DELETE FROM downloads WHERE canonical_key=?", (canonical_key,))
    con.commit()
    con.close()


def insert_downloads(records):
    if not records:
        return
    con = get_db()
    cur = con.cursor()
    cur.executemany(
        """
        INSERT INTO downloads(title, filename, url, canonical_key, video_id, folder, zip_file, created_at)
        VALUES(:title, :filename, :url, :canonical_key, :video_id, :folder, :zip_file, :created_at)
        """,
        records,
    )
    con.commit()
    con.close()


def list_downloads():
    con = get_db()
    cur = con.cursor()
    cur.execute(
        """
        SELECT id, title, filename, url, canonical_key, video_id, folder, zip_file, created_at
        FROM downloads
        ORDER BY id DESC
        """
    )
    rows = [dict(row) for row in cur.fetchall()]
    con.close()
    return rows


def get_zip_for_folder(folder_name):
    con = get_db()
    cur = con.cursor()
    cur.execute(
        "SELECT zip_file FROM downloads WHERE folder=? AND zip_file IS NOT NULL LIMIT 1",
        (folder_name,),
    )
    row = cur.fetchone()
    con.close()
    return row["zip_file"] if row else None


def folder_exists_in_db(folder_name):
    con = get_db()
    cur = con.cursor()
    cur.execute("SELECT id FROM downloads WHERE folder=? LIMIT 1", (folder_name,))
    row = cur.fetchone()
    con.close()
    return row is not None


def update_zip_for_folder(folder_name, zip_file):
    con = get_db()
    cur = con.cursor()
    cur.execute("UPDATE downloads SET zip_file=? WHERE folder=?", (zip_file, folder_name))
    con.commit()
    con.close()
