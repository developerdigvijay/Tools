"""Convert one video to an Android-friendly MP4 using FFmpeg."""

import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk, TclError, filedialog


def select_video():
    root = Tk()
    root.withdraw()
    try:
        return filedialog.askopenfilename(
            parent=root,
            title="Select a video to convert",
            filetypes=[("iPhone videos", "*.mov *.mp4 *.MOV *.MP4"), ("All files", "*")],
        )
    finally:
        root.destroy()


def convert_video(source):
    output = source.with_name(f"{source.stem}_converted.mp4")
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")

    # Keep unfinished files out of the way if FFmpeg fails or is interrupted.
    with TemporaryDirectory(dir=source.parent) as temp_dir:
        temp_file = Path(temp_dir) / "video.mp4"
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-nostdin",
                "-n", "-xerror", "-i", str(source),
                "-map", "0:V:0", "-map", "0:a:0?",
                "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                # Keep variable frame timing without B-frame reordering.
                "-fps_mode", "passthrough", "-enc_time_base:v", "demux", "-bf", "0",
                "-c:a", "aac", "-b:a", "192k",
                str(temp_file),
            ],
            check=True,
        )
        temp_file.rename(output)
    return output


def main():
    if not shutil.which("ffmpeg"):
        print("FFmpeg was not found. Install it and add it to PATH.", file=sys.stderr)
        return 1

    try:
        selected = select_video()
        if not selected:
            print("No video selected.")
            return 0

        print(f"Converting {selected}", flush=True)
        output = convert_video(Path(selected))
        print(f"Saved to {output}")
        return 0
    except subprocess.CalledProcessError as error:
        print(f"Conversion failed (FFmpeg exit code {error.returncode}).", file=sys.stderr)
    except (OSError, TclError) as error:
        print(f"Error: {error}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nConversion cancelled.", file=sys.stderr)
        return 130
    return 1


if __name__ == "__main__":
    sys.exit(main())
