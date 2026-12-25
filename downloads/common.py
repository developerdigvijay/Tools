"""Shared helpers for the download utilities."""

from __future__ import annotations

import os
import platform
import re
import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)
UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(
    name: str,
    fallback: str = "download",
    replacement: str = "",
    max_length: int = 180,
) -> str:
    """Return a cross-platform safe filename stem free of reserved Windows names."""
    clean = UNSAFE_FILENAME_RE.sub(replacement, name or "")
    clean = re.sub(r"\s+", " ", clean).strip(" .")
    if max_length > 0 and len(clean) > max_length:
        clean = clean[:max_length].strip(" .")
    if not clean:
        clean = fallback
    first_label = clean.split(".", 1)[0].rstrip(" ").upper()
    if first_label in WINDOWS_RESERVED_NAMES:
        clean = f"_{clean}"
        if max_length > 0 and len(clean) > max_length:
            clean = clean[:max_length].rstrip(" .") or f"_{fallback}"
    return clean


def common_ffmpeg_locations(script_dir: Path | None = None) -> list[Path]:
    """Return likely FFmpeg installation locations for the current OS."""
    env = os.environ
    system = platform.system()
    executable = "ffmpeg.exe" if system == "Windows" else "ffmpeg"
    locations: list[Path] = []
    if script_dir is not None:
        locations.extend(
            [
                script_dir / executable,
                script_dir / "ffmpeg" / "bin" / executable,
            ]
        )
    if system == "Windows":
        local_app_data = env.get("LOCALAPPDATA")
        user_profile = env.get("USERPROFILE")
        program_data = env.get("ProgramData") or "C:/ProgramData"
        program_files = env.get("ProgramFiles") or "C:/Program Files"
        if local_app_data:
            locations.extend(
                [
                    Path(local_app_data) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe",
                    Path(local_app_data) / "Microsoft" / "WinGet" / "Packages",
                ]
            )
        if user_profile:
            locations.append(Path(user_profile) / "scoop" / "shims" / "ffmpeg.exe")
        locations.extend(
            [
                Path(program_data) / "chocolatey" / "bin" / "ffmpeg.exe",
                Path("C:/ffmpeg/bin/ffmpeg.exe"),
                Path(program_files) / "ffmpeg" / "bin" / "ffmpeg.exe",
            ]
        )
    elif system == "Darwin":
        locations.extend(
            [
                Path("/opt/homebrew/bin/ffmpeg"),
                Path("/usr/local/bin/ffmpeg"),
                Path("/usr/bin/ffmpeg"),
            ]
        )
    else:
        locations.extend(
            [
                Path("/usr/bin/ffmpeg"),
                Path("/usr/local/bin/ffmpeg"),
                Path("/snap/bin/ffmpeg"),
            ]
        )
    return locations


def find_ffmpeg(script_dir: Path | None = None) -> str | None:
    """Locate FFmpeg via FFMPEG_PATH, PATH, or common install directories."""
    configured = os.environ.get("FFMPEG_PATH")
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        found = shutil.which(configured)
        if found:
            return str(Path(found).resolve())

    on_path = shutil.which("ffmpeg")
    if on_path:
        return str(Path(on_path).resolve())

    executable = "ffmpeg.exe" if platform.system() == "Windows" else "ffmpeg"
    for location in common_ffmpeg_locations(script_dir):
        try:
            if location.is_file():
                return str(location.resolve())
            if location.is_dir():
                for match in location.rglob(executable):
                    if match.is_file():
                        return str(match.resolve())
        except OSError:
            continue
    return None


def ffmpeg_install_instructions() -> str:
    """Return OS-appropriate FFmpeg installation guidance."""
    system = platform.system()
    if system == "Windows":
        return "Install FFmpeg with: winget install Gyan.FFmpeg"
    if system == "Darwin":
        return "Install FFmpeg with: brew install ffmpeg"
    return "Install FFmpeg with your package manager, e.g. sudo apt install ffmpeg"


def normalize_url(value: str) -> str | None:
    """Trim a URL and prepend https:// when no scheme is supplied."""
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    if "://" not in cleaned:
        cleaned = f"https://{cleaned}"
    return cleaned


def is_http_url(value: str) -> bool:
    """Return True when value normalizes to an HTTP(S) URL with a hostname."""
    normalized = normalize_url(value)
    if not normalized:
        return False
    try:
        parsed = urlsplit(normalized)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.hostname)


def is_valid_youtube_url(value: str) -> bool:
    """Accept standard YouTube video, Shorts, live, short-link, and playlist URLs."""
    normalized = normalize_url(value)
    if not normalized:
        return False
    try:
        parsed = urlsplit(normalized)
        hostname = (parsed.hostname or "").lower()
        query = parse_qs(parsed.query)
    except ValueError:
        return False

    if parsed.scheme not in ("http", "https"):
        return False
    if not (
        hostname == "youtu.be"
        or hostname == "youtube.com"
        or hostname.endswith(".youtube.com")
    ):
        return False

    path = parsed.path.rstrip("/")
    if hostname == "youtu.be":
        return bool(path.strip("/"))
    if path == "/watch":
        return bool(query.get("v") or query.get("list"))
    if path == "/playlist":
        return bool(query.get("list"))
    if path.startswith("/shorts/") or path.startswith("/live/"):
        remainder = path.split("/", 2)
        return len(remainder) >= 3 and bool(remainder[2])
    return bool(query.get("list"))


def is_playlist_url(value: str) -> bool:
    """Return True if a normalized URL points to a playlist or includes list=."""
    normalized = normalize_url(value)
    if not normalized:
        return False
    try:
        parsed = urlsplit(normalized)
        query = parse_qs(parsed.query)
    except ValueError:
        return False
    return parsed.path.rstrip("/") == "/playlist" or bool(query.get("list"))


def is_playlist_info(info: dict | None) -> bool:
    """Return True when a yt-dlp metadata dict describes a playlist."""
    if not info:
        return False
    return info.get("_type") == "playlist" or bool(info.get("entries"))


class QuietLogger:
    """yt-dlp logger that suppresses chatter while preserving the last error."""

    def __init__(self) -> None:
        self.last_error = ""

    def debug(self, message: str) -> None:
        pass

    def info(self, message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        pass

    def error(self, message: str) -> None:
        if message:
            self.last_error = str(message).strip()
