"""
Reliable command-line video downloader for YouTube and other yt-dlp sites.

Examples:
    python yt-video-downloader.py
    python yt-video-downloader.py "https://..." --quality 1080
    python yt-video-downloader.py "https://..." --quality audio-mp3 --playlist video
"""

import argparse
import os
import platform
import re
import shutil
import sys
from pathlib import Path

try:
    import yt_dlp
except ImportError:
    print("Missing dependency: yt-dlp.")
    print("Install it with: python -m pip install -U yt-dlp")
    sys.exit(1)


SCRIPT_DIR = Path(__file__).resolve().parent


def sanitize_filename(name):
    """Remove characters that are unsafe in filenames."""
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    clean = re.sub(r"\s+", " ", clean).strip(" .")
    return clean or "download"


def common_ffmpeg_locations():
    """Return likely FFmpeg installation locations for the current OS."""
    locations = []
    env = os.environ

    if platform.system() == "Windows":
        locations.extend([
            Path(env.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe",
            Path(env.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages",
            Path(env.get("USERPROFILE", "")) / "scoop" / "shims" / "ffmpeg.exe",
            Path("C:/ffmpeg/bin/ffmpeg.exe"),
            Path(env.get("ProgramFiles", "C:/Program Files")) / "ffmpeg" / "bin" / "ffmpeg.exe",
        ])
    else:
        locations.extend([
            Path("/opt/homebrew/bin/ffmpeg"),
            Path("/usr/local/bin/ffmpeg"),
            Path("/usr/bin/ffmpeg"),
            Path("/snap/bin/ffmpeg"),
        ])

    return [path for path in locations if str(path) not in ("", ".")]


def find_ffmpeg():
    """Find FFmpeg on PATH or in common installation locations."""
    from_path = shutil.which("ffmpeg")
    if from_path:
        return str(Path(from_path).resolve())

    for location in common_ffmpeg_locations():
        if location.is_dir():
            matches = list(location.rglob("ffmpeg.exe"))
            if matches:
                return str(matches[0].resolve())
        elif location.is_file():
            return str(location.resolve())

    return None


def print_ffmpeg_instructions():
    print("FFmpeg was not found.")
    if platform.system() == "Windows":
        print("Install it with: winget install Gyan.FFmpeg")
        print("Then close and reopen the terminal, or add FFmpeg's bin folder to PATH.")
    elif platform.system() == "Darwin":
        print("Install it with: brew install ffmpeg")
    else:
        print("Install it with your package manager, for example:")
        print("  Ubuntu/Debian: sudo apt install ffmpeg")
        print("  Fedora: sudo dnf install ffmpeg")


def classify_download_error(error):
    message = str(error)
    lower = message.lower()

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


class QuietLogger:
    def debug(self, message):
        pass

    def info(self, message):
        pass

    def warning(self, message):
        pass

    def error(self, message):
        pass


def fetch_info(url, noplaylist=False):
    options = {
        "noplaylist": noplaylist,
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "ignoreerrors": False,
        "logger": QuietLogger(),
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        return ydl.extract_info(url, download=False)


def is_playlist(info):
    if not info:
        return False
    return info.get("_type") == "playlist" or bool(info.get("entries"))


def choose_playlist_mode(info, args):
    if args.playlist:
        return args.playlist

    print("\nThis URL appears to be a playlist.")
    print("1. Download the entire playlist")
    print("2. Download only the linked video")

    choice = input("Choose 1 or 2 [1]: ").strip() or "1"
    if choice == "2":
        return "video"
    return "playlist"


def available_heights(info):
    if not info:
        return []
    formats = info.get("formats") or []
    heights = {
        int(formats_item["height"])
        for formats_item in formats
        if formats_item.get("height")
        and formats_item.get("vcodec") not in (None, "none")
    }
    return sorted(heights, reverse=True)


def quality_format(choice):
    choices = {
        "1080": "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "720": "bestvideo[height<=720]+bestaudio/best[height<=720]",
        "480": "bestvideo[height<=480]+bestaudio/best[height<=480]",
        "best": "bestvideo+bestaudio/best",
        "audio-mp3": "bestaudio/best",
    }
    return choices.get(choice, choices["best"])


def choose_quality(info, args):
    if args.quality:
        choice = args.quality
        if choice not in ("best", "1080", "720", "480", "audio-mp3"):
            print(f"Invalid quality '{choice}'.")
            return None
        return choice

    heights = available_heights(info)
    options = ["best"]
    for height in (1080, 720, 480):
        if not heights or height in heights or any(h >= height for h in heights):
            options.append(str(height))
    options.append("audio-mp3")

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

    choice = input(f"Choose 1-{len(options)} [1]: ").strip()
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


def download_progress_hook(data):
    if data["status"] == "downloading":
        percent = data.get("_percent_str", "").strip()
        speed = data.get("_speed_str", "").strip()
        if percent:
            print(f"\rDownloading: {percent} {speed}", end="", flush=True)
    elif data["status"] == "finished":
        print("\nDownload complete. Processing file...")


def build_output_template(output_dir, playlist_mode):
    if playlist_mode == "playlist":
        return str(output_dir / "%(playlist_index)03d - %(title)s.%(ext)s")
    return str(output_dir / "%(title)s [%(height)sp].%(ext)s")


def download(url, quality, ffmpeg_path, output_dir, playlist_mode, noplaylist):
    is_audio = quality == "audio-mp3"
    options = {
        "format": quality_format(quality),
        "noplaylist": noplaylist,
        "ignoreerrors": False,
        "no_warnings": False,
        "concurrent_fragment_downloads": 1,
        "ffmpeg_location": ffmpeg_path,
        "outtmpl": build_output_template(output_dir, playlist_mode),
        "progress_hooks": [download_progress_hook],
        "logger": QuietLogger(),
    }

    if is_audio:
        options["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]
        options["outtmpl"] = str(output_dir / "%(title)s.%(ext)s")
        if playlist_mode == "playlist":
            options["outtmpl"] = str(output_dir / "%(playlist_index)03d - %(title)s.%(ext)s")

    with yt_dlp.YoutubeDL(options) as ydl:
        ydl.download([url])


def parse_args():
    parser = argparse.ArgumentParser(description="Download a video or playlist.")
    parser.add_argument("url", nargs="?", help="Video or playlist URL")
    parser.add_argument(
        "--quality",
        choices=["best", "1080", "720", "480", "audio-mp3"],
        help="Preferred quality",
    )
    parser.add_argument(
        "--playlist",
        choices=["playlist", "video"],
        help="For playlists: download the whole playlist or only the linked video",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=SCRIPT_DIR,
        help="Output folder (default: folder containing this script)",
    )
    return parser, parser.parse_args()


def main():
    parser, args = parse_args()
    url = args.url.strip() if args.url else input("Enter the video or playlist URL: ").strip()

    if not url:
        print("No URL was entered.")
        return 1

    ffmpeg_path = find_ffmpeg()
    if not ffmpeg_path:
        print_ffmpeg_instructions()
        return 1

    try:
        print("\nFetching video information...")
        info = fetch_info(url, noplaylist=False)

        if not info:
            print("Could not read information for this URL.")
            return 1

        playlist_mode = "video"
        noplaylist = True
        if is_playlist(info):
            playlist_mode = choose_playlist_mode(info, args)
            noplaylist = playlist_mode == "video"

            if playlist_mode == "playlist":
                playlist_title = sanitize_filename(info.get("title") or "Playlist")
                output_dir = args.output.expanduser().resolve() / playlist_title
            else:
                output_dir = args.output.expanduser().resolve()
        else:
            output_dir = args.output.expanduser().resolve()

        quality_info = info
        entries = info.get("entries")
        if is_playlist(info) and entries:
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
            url,
            quality,
            ffmpeg_path,
            output_dir,
            playlist_mode,
            noplaylist,
        )
        print("\nFinished successfully.")
        return 0

    except yt_dlp.utils.UnsupportedError:
        print("This URL is not supported or the link is invalid.")
        return 1
    except yt_dlp.utils.DownloadError as error:
        print(classify_download_error(error))
        return 1
    except (TimeoutError, ConnectionError, OSError) as error:
        print(f"Network or file error: {error}")
        return 1
    except KeyboardInterrupt:
        print("\nDownload cancelled.")
        return 130
    except Exception as error:
        if getattr(error, "name", "") in ("network", "NetworkError"):
            print("Network error: check your internet connection and try again.")
        else:
            print(classify_download_error(error))
        return 1


if __name__ == "__main__":
    sys.exit(main())
