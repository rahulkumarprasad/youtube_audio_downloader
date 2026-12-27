import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_PATH = os.path.join(BASE_DIR, "downloads")
AUDIO_FORMAT = "mp3"
QUALITY = "192"
DB_NAME = os.path.join(BASE_DIR, "downloads.db")
MAX_SONGS_DEFAULT = 20
MAX_SONGS_LIMIT = 100
MAX_CONCURRENT_DOWNLOADS = 4
MAX_ACTIVE_JOBS = 2
HOST = "0.0.0.0"
PORT = 5000
