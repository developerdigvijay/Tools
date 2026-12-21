"""Download YouTube audio as an MP3 next to this script."""

import importlib
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


SCRIPT_DIR = Path(__file__).resolve().parent


def load_yt_dlp():
    """Import yt-dlp, installing it into the active Python if needed."""
    try:
        return importlib.import_module("yt_dlp")
    except ImportError:
        print("yt-dlp is not installed. Installing it for this Python...")

    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "yt-dlp"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        importlib.invalidate_caches()
        return importlib.import_module("yt_dlp")
    except subprocess.CalledProcessError as error:
        if error.returncode == 2 or "permission" in (error.stdout or "").lower():
            print("Could not install yt-dlp because pip did not have permission.")
            print("Try: python -m pip install --user yt-dlp")
        else:
            print("Could not install yt-dlp. Check your internet connection and pip setup.")
        return None
    except (ImportError, OSError) as error:
        if isinstance(error, PermissionError):
            print("Could not install yt-dlp because pip did not have permission.")
            print("Try: python -m pip install --user yt-dlp")
        else:
            print("Could not install or load yt-dlp. Check your Python and pip setup.")
        return None


def ffmpeg_candidates():
    env = os.environ
    if platform.system() == "Windows":
        paths = [
            Path(env.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe",
            Path(env.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages",
            Path(env.get("USERPROFILE", "")) / "scoop" / "shims" / "ffmpeg.exe",
            Path(env.get("ProgramData", "C:/ProgramData")) / "chocolatey" / "bin" / "ffmpeg.exe",
            Path("C:/ffmpeg/bin/ffmpeg.exe"),
            Path(env.get("ProgramFiles", "C:/Program Files")) / "ffmpeg" / "bin" / "ffmpeg.exe",
        ]
    elif platform.system() == "Darwin":
        paths = [
            Path("/opt/homebrew/bin/ffmpeg"),
            Path("/usr/local/bin/ffmpeg"),
            Path("/usr/bin/ffmpeg"),
        ]
    else:
        paths = [
            Path("/usr/bin/ffmpeg"),
            Path("/usr/local/bin/ffmpeg"),
            Path("/snap/bin/ffmpeg"),
        ]
    return [path for path in paths if str(path) not in ("", ".")]


def find_ffmpeg():
    """Return the FFmpeg binary path, searching PATH and common install folders."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return str(Path(ffmpeg).resolve())

    for candidate in ffmpeg_candidates():
        if candidate.is_file():
            return str(candidate.resolve())
        if candidate.is_dir():
            executable = "ffmpeg.exe" if platform.system() == "Windows" else "ffmpeg"
            for match in candidate.rglob(executable):
                if match.is_file():
                    return str(match.resolve())
    return None


def explain_missing_ffmpeg():
    print("FFmpeg was not found. Install it, then run this downloader again.")
    if platform.system() == "Windows":
        print("Windows: winget install Gyan.FFmpeg")
        print("If already installed, add its bin folder to PATH.")
    elif platform.system() == "Darwin":
        print("macOS: brew install ffmpeg")
    else:
        print("Ubuntu/Debian: sudo apt install ffmpeg")
        print("Fedora: sudo dnf install ffmpeg")


def normalize_url(value):
    value = value.strip()
    if not value:
        return None
    if "://" not in value:
        value = "https://" + value
    return value


def is_valid_youtube_url(value):
    """Accept standard YouTube video, Shorts, short-link, and playlist URLs."""
    normalized = normalize_url(value)
    if not normalized:
        return False

    try:
        parsed = urlsplit(normalized)
        hostname = (parsed.hostname or "").lower()
        query = parse_qs(parsed.query)
    except ValueError:
        return False

    is_youtube = hostname == "youtu.be" or hostname == "youtube.com" or hostname.endswith(".youtube.com")
    if not is_youtube or parsed.scheme not in ("http", "https"):
        return False

    path = parsed.path.rstrip("/")
    if hostname == "youtu.be":
        return bool(path.strip("/"))
    if path == "/watch":
        return bool(query.get("v") or query.get("list"))
    if path == "/playlist":
        return bool(query.get("list"))
    if path.startswith("/shorts/"):
        return bool(path[len("/shorts/"):].split("/")[0])
    return bool(query.get("list"))


def prompt_for_url():
    while True:
        try:
            raw_url = input("Enter the YouTube video or playlist URL: ")
        except EOFError:
            print("\nNo URL was provided.")
            return None

        url = normalize_url(raw_url)
        if url and is_valid_youtube_url(url):
            return url
        print("That doesn't look like a valid YouTube video or playlist URL. Please try again.")


def readable_download_error(error):
    message = str(error).lower()
    if any(term in message for term in ("private", "sign in", "login required")):
        return "This video is private or requires an account you are not signed in to."
    if any(term in message for term in ("unavailable", "removed", "not available", "region")):
        return "This video is unavailable, removed, or restricted in your location."
    if any(term in message for term in ("timed out", "connection", "network", "http error")):
        return "Network error: check your connection and try again."
    if any(term in message for term in ("permission", "access is denied", "errno 13", "errno 5")):
        return f"Permission denied writing to the script folder: {SCRIPT_DIR}"
    if any(term in message for term in ("ffmpeg", "postprocessing")):
        return "FFmpeg could not process the audio. Check that FFmpeg is installed and accessible."
    return "Could not download this audio. Check the URL and try again."


class QuietLogger:
    def __init__(self):
        self.last_error = ""

    def debug(self, message):
        pass

    def info(self, message):
        pass

    def warning(self, message):
        pass

    def error(self, message):
        self.last_error = message


def download_audio(yt_dlp, url, ffmpeg_path):
    output_template = str(SCRIPT_DIR / "%(title)s.%(ext)s")
    logger = QuietLogger()
    options = {
        "format": "bestaudio/best",
        "outtmpl": output_template,
        "noplaylist": True,
        "quiet": False,
        "no_warnings": True,
        "logger": logger,
        "ffmpeg_location": ffmpeg_path,
        "windowsfilenames": True,
        "trim_file_name": 180,
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
    }

    with yt_dlp.YoutubeDL(options) as downloader:
        result = downloader.download([url])
        if result:
            raise yt_dlp.utils.DownloadError(logger.last_error or "Download failed")


def main():
    yt_dlp = load_yt_dlp()
    if yt_dlp is None:
        return 1

    ffmpeg_path = find_ffmpeg()
    if not ffmpeg_path:
        explain_missing_ffmpeg()
        return 1

    url = prompt_for_url()
    if url is None:
        return 1

    print(f"Saving MP3 to: {SCRIPT_DIR}")
    try:
        download_audio(yt_dlp, url, ffmpeg_path)
        print("Audio download completed successfully.")
        return 0
    except yt_dlp.utils.DownloadError as error:
        print(readable_download_error(error))
        return 1
    except PermissionError:
        print(f"Permission denied writing to the script folder: {SCRIPT_DIR}")
        return 1
    except (TimeoutError, ConnectionError):
        print("Network error: check your connection and try again.")
        return 1
    except KeyboardInterrupt:
        print("\nDownload cancelled.")
        return 130
    except OSError as error:
        if error.errno in (13, 5):
            print(f"Permission denied writing to the script folder: {SCRIPT_DIR}")
        else:
            print("A file or system error interrupted the download.")
        return 1
    except Exception:
        print("An unexpected error interrupted the download. Check the URL and try again.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
