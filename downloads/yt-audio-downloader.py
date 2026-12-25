"""Download YouTube audio tracks or playlists using yt-dlp and FFmpeg."""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

try:
    from .common import (
        QuietLogger,
        ffmpeg_install_instructions,
        find_ffmpeg,
        is_playlist_info,
        is_playlist_url,
        is_valid_youtube_url,
        normalize_url,
        sanitize_filename,
    )
except ImportError:
    from common import (
        QuietLogger,
        ffmpeg_install_instructions,
        find_ffmpeg,
        is_playlist_info,
        is_playlist_url,
        is_valid_youtube_url,
        normalize_url,
        sanitize_filename,
    )


SCRIPT_DIR = Path(__file__).resolve().parent
AUDIO_FORMATS = ("mp3", "m4a", "opus", "wav", "flac")
LOSSY_FORMATS = frozenset({"mp3", "m4a", "opus"})
BITRATES = ("128", "192", "256", "320")


def load_yt_dlp():
    """Import yt-dlp or print installation instructions without modifying the environment."""
    try:
        return importlib.import_module("yt_dlp")
    except ImportError:
        print("Missing dependency: yt-dlp.", file=sys.stderr)
        print("Install it with: python -m pip install -U yt-dlp", file=sys.stderr)
        return None


def explain_missing_ffmpeg() -> None:
    print("FFmpeg was not found. Install it, then run this downloader again.", file=sys.stderr)
    print(ffmpeg_install_instructions(), file=sys.stderr)


def prompt_for_url() -> str | None:
    while True:
        try:
            raw_url = input("Enter the YouTube video or playlist URL: ")
        except EOFError:
            print("\nNo URL was provided.", file=sys.stderr)
            return None

        url = normalize_url(raw_url)
        if url and is_valid_youtube_url(url):
            return url
        print("That doesn't look like a valid YouTube video or playlist URL. Please try again.")


def choose_playlist_mode(url: str, info: dict | None, requested: str | None) -> str:
    if requested in ("playlist", "video"):
        return requested
    if not (is_playlist_info(info) or is_playlist_url(url)):
        return "video"
    if not sys.stdin.isatty():
        return "playlist"

    print("\nThis URL appears to be a playlist.")
    print("1. Download the entire playlist")
    print("2. Download only the linked video")
    try:
        choice = input("Choose 1 or 2 [1]: ").strip() or "1"
    except EOFError:
        return "playlist"
    return "video" if choice == "2" else "playlist"


def readable_download_error(error: object, output_dir: Path = SCRIPT_DIR) -> str:
    message = str(error).lower()
    if any(term in message for term in ("private", "sign in", "login required")):
        return "This video is private or requires an account you are not signed in to."
    if any(term in message for term in ("unavailable", "removed", "not available", "region")):
        return "This video is unavailable, removed, or restricted in your location."
    if any(term in message for term in ("timed out", "connection", "network", "http error")):
        return "Network error: check your connection and try again."
    if any(term in message for term in ("permission", "access is denied", "errno 13", "errno 5")):
        return f"Permission denied writing to: {output_dir}"
    if any(term in message for term in ("ffmpeg", "postprocessing")):
        return "FFmpeg could not process the audio. Check that FFmpeg is installed and accessible."
    return "Could not download this audio. Check the URL and try again."


def fetch_info(yt_dlp, url: str, logger: QuietLogger) -> dict | None:
    options = {
        "noplaylist": False,
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "ignoreerrors": False,
        "logger": logger,
    }
    with yt_dlp.YoutubeDL(options) as downloader:
        return downloader.extract_info(url, download=False)


def build_output_dir(base_dir: Path, info: dict | None, playlist_mode: str) -> Path:
    resolved = base_dir.expanduser().resolve()
    if playlist_mode == "playlist":
        title = sanitize_filename((info or {}).get("title") or "Playlist", fallback="Playlist")
        return resolved / title
    return resolved


def build_ydl_options(
    output_dir: Path,
    ffmpeg_path: str,
    audio_format: str,
    bitrate: str,
    playlist_mode: str,
    logger: QuietLogger,
) -> dict:
    postprocessor = {
        "key": "FFmpegExtractAudio",
        "preferredcodec": audio_format,
    }
    if audio_format in LOSSY_FORMATS:
        postprocessor["preferredquality"] = bitrate

    template_name = (
        "%(playlist_index)03d - %(title)s.%(ext)s"
        if playlist_mode == "playlist"
        else "%(title)s.%(ext)s"
    )
    return {
        "format": "bestaudio/best",
        "outtmpl": str(output_dir / template_name),
        "noplaylist": playlist_mode != "playlist",
        "quiet": False,
        "no_warnings": True,
        "logger": logger,
        "ffmpeg_location": ffmpeg_path,
        "windowsfilenames": True,
        "trim_file_name": 180,
        "postprocessors": [postprocessor],
    }


def download_audio(
    yt_dlp,
    url: str,
    ffmpeg_path: str,
    output_dir: Path = SCRIPT_DIR,
    audio_format: str = "mp3",
    bitrate: str = "192",
    playlist_mode: str = "video",
) -> None:
    logger = QuietLogger()
    options = build_ydl_options(
        output_dir=output_dir,
        ffmpeg_path=ffmpeg_path,
        audio_format=audio_format,
        bitrate=bitrate,
        playlist_mode=playlist_mode,
        logger=logger,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    with yt_dlp.YoutubeDL(options) as downloader:
        result = downloader.download([url])
        if result:
            raise yt_dlp.utils.DownloadError(logger.last_error or "Download failed")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download YouTube audio or playlists.")
    parser.add_argument("url", nargs="?", help="YouTube video or playlist URL")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=SCRIPT_DIR,
        help="Output folder (default: folder containing this script)",
    )
    parser.add_argument(
        "--format",
        choices=AUDIO_FORMATS,
        default="mp3",
        help="Target audio format (default: mp3)",
    )
    parser.add_argument(
        "--bitrate",
        choices=BITRATES,
        default="192",
        help="Audio bitrate in kbps for lossy formats (default: 192)",
    )
    parser.add_argument(
        "--playlist",
        choices=("playlist", "video"),
        help="For playlists: download the entire playlist or only the linked video",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    yt_dlp = load_yt_dlp()
    if yt_dlp is None:
        return 1

    ffmpeg_path = find_ffmpeg(SCRIPT_DIR)
    if not ffmpeg_path:
        explain_missing_ffmpeg()
        return 1

    if args.url is not None:
        url = normalize_url(args.url)
        if not url or not is_valid_youtube_url(url):
            print("Invalid YouTube video or playlist URL.", file=sys.stderr)
            return 1
    else:
        url = prompt_for_url()
        if url is None:
            return 1

    info_logger = QuietLogger()
    target_dir = args.output.expanduser().resolve()
    try:
        info = fetch_info(yt_dlp, url, info_logger)
        playlist_mode = choose_playlist_mode(url, info, args.playlist)
        target_dir = build_output_dir(args.output, info, playlist_mode)
        print(f"Saving {args.format.upper()} to: {target_dir}")
        download_audio(
            yt_dlp=yt_dlp,
            url=url,
            ffmpeg_path=ffmpeg_path,
            output_dir=target_dir,
            audio_format=args.format,
            bitrate=args.bitrate,
            playlist_mode=playlist_mode,
        )
        print("Audio download completed successfully.")
        return 0
    except yt_dlp.utils.DownloadError as error:
        print(readable_download_error(info_logger.last_error or error, target_dir), file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Permission denied writing to: {target_dir}", file=sys.stderr)
        return 1
    except (TimeoutError, ConnectionError):
        print("Network error: check your connection and try again.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nDownload cancelled.", file=sys.stderr)
        return 130
    except OSError as error:
        if error.errno in (13, 5):
            print(f"Permission denied writing to: {target_dir}", file=sys.stderr)
        else:
            print("A file or system error interrupted the download.", file=sys.stderr)
        return 1
    except Exception:
        print("An unexpected error interrupted the download. Check the URL and try again.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
