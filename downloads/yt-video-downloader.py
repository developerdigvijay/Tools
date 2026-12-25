"""Reliable command-line video downloader for YouTube and other yt-dlp sites."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import yt_dlp
except ImportError:
    yt_dlp = None

try:
    from .common import (
        QuietLogger,
        ffmpeg_install_instructions,
        find_ffmpeg,
        is_http_url,
        is_playlist_info,
        normalize_url,
        sanitize_filename,
    )
except ImportError:
    from common import (
        QuietLogger,
        ffmpeg_install_instructions,
        find_ffmpeg,
        is_http_url,
        is_playlist_info,
        normalize_url,
        sanitize_filename,
    )


SCRIPT_DIR = Path(__file__).resolve().parent
QUALITIES = ("best", "1080", "720", "480", "audio-mp3")


def print_ffmpeg_instructions() -> None:
    print("FFmpeg was not found.", file=sys.stderr)
    print(ffmpeg_install_instructions(), file=sys.stderr)
    print("Then close and reopen the terminal, or add FFmpeg's bin folder to PATH.", file=sys.stderr)


def classify_download_error(error: object) -> str:
    lower = str(error).lower()
    if "network" in lower or "timed out" in lower or "connection" in lower:
        return "Network error: check your internet connection and try again."
    if "private" in lower:
        return "This video is private or requires an account you are not signed in to."
    if "unavailable" in lower or "not available" in lower or "removed" in lower:
        return "This video is unavailable, removed, restricted, or may be private."
    if "unsupported url" in lower or "invalid url" in lower or "not a valid url" in lower:
        return "The URL is invalid or unsupported. Check it and try again."
    if "sign in" in lower or "login" in lower or "captcha" in lower:
        return "The site requires sign-in or verification that this downloader cannot complete."
    if "ffmpeg" in lower:
        return "FFmpeg is missing or could not run. Install FFmpeg and try again."
    return "The download could not be completed. Check the URL and internet connection."


def fetch_info(url: str, noplaylist: bool = False, logger: QuietLogger | None = None) -> dict | None:
    active_logger = logger or QuietLogger()
    options = {
        "noplaylist": noplaylist,
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "ignoreerrors": False,
        "logger": active_logger,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        return ydl.extract_info(url, download=False)


def choose_playlist_mode(info: dict | None, args: argparse.Namespace) -> str:
    if args.playlist:
        return args.playlist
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


def available_heights(info: dict | None) -> list[int]:
    if not info:
        return []
    formats = info.get("formats") or []
    heights = {
        int(item["height"])
        for item in formats
        if item.get("height") and item.get("vcodec") not in (None, "none")
    }
    return sorted(heights, reverse=True)


def quality_format(choice: str) -> str:
    choices = {
        "1080": "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "720": "bestvideo[height<=720]+bestaudio/best[height<=720]",
        "480": "bestvideo[height<=480]+bestaudio/best[height<=480]",
        "best": "bestvideo+bestaudio/best",
        "audio-mp3": "bestaudio/best",
    }
    return choices.get(choice, choices["best"])


def choose_quality(info: dict | None, args: argparse.Namespace) -> str | None:
    if args.quality:
        if args.quality not in QUALITIES:
            print(f"Invalid quality '{args.quality}'.", file=sys.stderr)
            return None
        return args.quality

    heights = available_heights(info)
    options = ["best"]
    for height in (1080, 720, 480):
        if not heights or height in heights or any(h >= height for h in heights):
            options.append(str(height))
    options.append("audio-mp3")

    if not sys.stdin.isatty():
        return "best"

    print("\nChoose a download quality:")
    labels = {
        "best": "Best available",
        "1080": "1080p or lower",
        "720": "720p or lower",
        "480": "480p or lower",
        "audio-mp3": "Audio-only MP3",
    }
    for index, option in enumerate(options, 1):
        print(f"{index}. {labels[option]}")

    try:
        choice = input(f"Choose 1-{len(options)} [1]: ").strip()
    except EOFError:
        return "best"
    if not choice:
        return "best"
    try:
        index = int(choice)
        if 1 <= index <= len(options):
            return options[index - 1]
    except ValueError:
        pass

    print("Invalid selection; using best available.")
    return "best"


def download_progress_hook(data: dict) -> None:
    if data.get("status") == "downloading":
        percent = (data.get("_percent_str") or "").strip()
        speed = (data.get("_speed_str") or "").strip()
        if percent:
            print(f"\rDownloading: {percent} {speed}", end="", flush=True)
    elif data.get("status") == "finished":
        print("\nDownload complete. Processing file...")


def build_output_template(output_dir: Path, playlist_mode: str, is_audio: bool = False) -> str:
    if playlist_mode == "playlist":
        return str(output_dir / "%(playlist_index)03d - %(title)s.%(ext)s")
    if is_audio:
        return str(output_dir / "%(title)s.%(ext)s")
    return str(output_dir / "%(title)s%(height& [{}p]|)s.%(ext)s")


def build_ydl_options(
    quality: str,
    ffmpeg_path: str,
    output_dir: Path,
    playlist_mode: str,
    noplaylist: bool,
    no_overwrites: bool,
    logger: QuietLogger,
) -> dict:
    is_audio = quality == "audio-mp3"
    options: dict = {
        "format": quality_format(quality),
        "noplaylist": noplaylist,
        "ignoreerrors": False,
        "no_warnings": False,
        "nooverwrites": no_overwrites,
        "windowsfilenames": True,
        "trim_file_name": 180,
        "concurrent_fragment_downloads": 1,
        "ffmpeg_location": ffmpeg_path,
        "outtmpl": build_output_template(output_dir, playlist_mode, is_audio=is_audio),
        "progress_hooks": [download_progress_hook],
        "logger": logger,
    }
    if is_audio:
        options["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]
    return options


def download(
    url: str,
    quality: str,
    ffmpeg_path: str,
    output_dir: Path,
    playlist_mode: str,
    noplaylist: bool,
    no_overwrites: bool = False,
) -> None:
    logger = QuietLogger()
    options = build_ydl_options(
        quality=quality,
        ffmpeg_path=ffmpeg_path,
        output_dir=output_dir,
        playlist_mode=playlist_mode,
        noplaylist=noplaylist,
        no_overwrites=no_overwrites,
        logger=logger,
    )
    with yt_dlp.YoutubeDL(options) as ydl:
        result = ydl.download([url])
        if result:
            raise yt_dlp.utils.DownloadError(logger.last_error or "Download failed")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download a video or playlist.")
    parser.add_argument("url", nargs="?", help="Video or playlist URL")
    parser.add_argument("--quality", choices=QUALITIES, help="Preferred quality")
    parser.add_argument(
        "--playlist",
        choices=("playlist", "video"),
        help="For playlists: download the whole playlist or only the linked video",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=SCRIPT_DIR,
        help="Output folder (default: folder containing this script)",
    )
    parser.add_argument(
        "--no-overwrites",
        action="store_true",
        help="Skip files that already exist in the output folder",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if yt_dlp is None:
        print("Missing dependency: yt-dlp.", file=sys.stderr)
        print("Install it with: python -m pip install -U yt-dlp", file=sys.stderr)
        return 1

    args = parse_args(argv)
    if args.url:
        raw_url = args.url
    else:
        try:
            raw_url = input("Enter the video or playlist URL: ")
        except EOFError:
            print("No URL was entered.", file=sys.stderr)
            return 1

    url = normalize_url(raw_url)
    if not url or not is_http_url(url):
        print("No valid HTTP(S) URL was entered.", file=sys.stderr)
        return 1

    ffmpeg_path = find_ffmpeg(SCRIPT_DIR)
    if not ffmpeg_path:
        print_ffmpeg_instructions()
        return 1

    info_logger = QuietLogger()
    try:
        print("\nFetching video information...")
        info = fetch_info(url, noplaylist=False, logger=info_logger)
        if not info:
            print("Could not read information for this URL.", file=sys.stderr)
            return 1

        playlist_mode = "video"
        noplaylist = True
        if is_playlist_info(info):
            playlist_mode = choose_playlist_mode(info, args)
            noplaylist = playlist_mode == "video"
            if playlist_mode == "playlist":
                playlist_title = sanitize_filename(info.get("title") or "Playlist", fallback="Playlist")
                output_dir = args.output.expanduser().resolve() / playlist_title
            else:
                output_dir = args.output.expanduser().resolve()
        else:
            output_dir = args.output.expanduser().resolve()

        quality_info = info
        entries = info.get("entries")
        if is_playlist_info(info) and entries:
            for entry in entries:
                if entry:
                    quality_info = entry
                    entry_url = entry.get("url") or entry.get("webpage_url")
                    if entry_url and not entry.get("formats"):
                        try:
                            quality_info = fetch_info(entry_url, noplaylist=True)
                        except yt_dlp.utils.DownloadError:
                            pass
                    break

        quality = choose_quality(quality_info, args)
        if not quality:
            return 1

        output_dir.mkdir(parents=True, exist_ok=True)
        print(f"\nSaving to: {output_dir}")
        print("Starting download...")
        download(
            url=url,
            quality=quality,
            ffmpeg_path=ffmpeg_path,
            output_dir=output_dir,
            playlist_mode=playlist_mode,
            noplaylist=noplaylist,
            no_overwrites=args.no_overwrites,
        )
        print("\nFinished successfully.")
        return 0
    except yt_dlp.utils.UnsupportedError:
        print("This URL is not supported or the link is invalid.", file=sys.stderr)
        return 1
    except yt_dlp.utils.DownloadError as error:
        print(classify_download_error(info_logger.last_error or error), file=sys.stderr)
        return 1
    except (TimeoutError, ConnectionError, OSError) as error:
        print(f"Network or file error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nDownload cancelled.", file=sys.stderr)
        return 130
    except Exception as error:
        if getattr(error, "name", "") in ("network", "NetworkError"):
            print("Network error: check your internet connection and try again.", file=sys.stderr)
        else:
            print(classify_download_error(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
