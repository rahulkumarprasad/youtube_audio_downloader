import os
from pathlib import Path

from config import DOWNLOAD_PATH


def download_root():
    return Path(DOWNLOAD_PATH).resolve()


def safe_join(*parts):
    root = download_root()
    candidate = root.joinpath(*parts).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate


def is_within_downloads(path):
    try:
        Path(path).resolve().relative_to(download_root())
        return True
    except (ValueError, OSError):
        return False


def ensure_download_dir():
    os.makedirs(DOWNLOAD_PATH, exist_ok=True)
    os.makedirs(os.path.join(DOWNLOAD_PATH, "prepared_zip_files"), exist_ok=True)
