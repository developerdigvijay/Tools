"""Change speed and pitch, add convolution reverb and export a new audio file."""

import argparse
import array
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

PRESETS = {
    # speed, room level, decay in seconds
    "light": (0.94, 0.15, 0.75),
    "classic": (0.85, 0.30, 1.6),
    "deep": (0.78, 0.43, 2.4),
    "extreme": (0.65, 0.35, 2.8),
    "sped-up": (1.18, 0.0, 1.0),
    "reverb-only": (1.0, 0.32, 1.8),
}
FORMATS = {"mp3": "libmp3lame", "wav": "pcm_s24le", "flac": "flac"}


def choose_file() -> Path | None:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as exc:
        raise RuntimeError("Install Tk or supply a file on the command line.") from exc
    try:
        root = tk.Tk()
        root.withdraw()
        try:
            name = filedialog.askopenfilename(title="Select an audio file")
            return Path(name) if name else None
        finally:
            root.destroy()
    except tk.TclError as exc:
        raise RuntimeError(
            "No desktop. Supply an audio path on the command line."
        ) from exc


def impulse(path: Path, rate: int, decay: float) -> None:
    """Build a short diffuse room response with early reflections and a -60 dB tail."""
    rng = random.Random(42)
    length = round(rate * decay)
    gain = math.sqrt(42 / length)
    data = array.array("h")
    reflections = {
        round(t * rate): amp
        for t, amp in [(0.018, 0.25), (0.029, -0.18), (0.043, 0.14)]
    }
    for i in range(length):
        tail = (
            gain * rng.uniform(-1, 1) * math.exp(-6.908 * i / length)
            if i > 0.013 * rate
            else 0
        )
        data.append(round(32767 * (tail + reflections.get(i, 0))))
    if sys.byteorder != "little":
        data.byteswap()
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", ""))
        stream.writeframes(data.tobytes())


def inspect_media(probe: str, source: Path) -> tuple[int, float, int | None]:
    command = [
        probe,
        "-v",
        "error",
        "-protocol_whitelist",
        "file,pipe",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(source),
    ]
    response = subprocess.run(command, capture_output=True, timeout=30)
    if response.returncode:
        raise ValueError("FFprobe could not read this media file.")
    info = json.loads(response.stdout)
    streams = info.get("streams", [])
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    if not audio:
        raise ValueError("No audio track found.")
    art = next(
        (s["index"] for s in streams if s.get("disposition", {}).get("attached_pic")),
        None,
    )
    rate = int(audio["sample_rate"])
    duration = float(info.get("format", {}).get("duration", 0))
    return rate, duration, art


def filter_graph(rate: int, args: argparse.Namespace) -> str:
    first = f"[0:a:0]aresample={rate},asetrate={round(rate * args.speed)},aresample={rate},aformat=sample_fmts=fltp"
    if args.bass:
        first += f",bass=g={args.bass}:f=100"
    if args.wet and args.reverb:
        first += (
            f",apad=pad_dur={args.decay},asplit=2[direct][room];"
            f"[room][1:a]afir=irfmt=mono:irnorm=-1:minp=1024[wet];"
            f"[direct][wet]amix=inputs=2:normalize=0:weights='{args.dry} {args.wet * args.reverb}'"
        )
    else:
        first += f",volume={args.dry}"
    if args.normalize:
        first += ",dynaudnorm=f=250:g=15:p=0.85:m=5:t=0.001"
    return (
        first
        + f",aresample={rate},alimiter=limit=0.89:level=0:latency=1,asetnsamples=n=4096:p=0[out]"
    )


def render(command: list[str], duration: float, log: Path) -> None:
    last = -10
    with log.open("w+b") as errors:
        with subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=errors,
            text=True,
            encoding="utf-8",
            errors="replace",
        ) as job:
            try:
                for line in job.stdout:
                    key, _, value = line.strip().partition("=")
                    if key == "out_time_us" and value.isdigit() and duration > 0:
                        percent = min(99, int(int(value) / 10000 / duration))
                        if percent >= last + 10:
                            print(f"Processing {percent}%", flush=True)
                            last = percent
                status = job.wait()
            except BaseException:
                job.kill()
                raise
        if status:
            errors.seek(0)
            raise RuntimeError(
                errors.read(1800).decode("utf-8", "replace").strip() or "FFmpeg failed"
            )


def process_audio(source: Path, args: argparse.Namespace) -> Path:
    if not source.is_file() or not source.stat().st_size:
        raise ValueError(f"Missing or empty input: {source}")
    binary, probe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not binary or not probe:
        raise RuntimeError(
            "Install FFmpeg with FFprobe and add both executables to PATH."
        )
    outdir = args.output or source.parent
    target = outdir / f"{source.stem}_{args.preset}.{args.format}"
    if target.exists():
        raise FileExistsError(f"Output exists: {target}. Choose another directory.")
    print("Reading audio…", flush=True)
    rate, duration, art = inspect_media(probe, source)
    if args.format == "mp3" and rate not in {44100, 48000}:
        rate = 44100
    if not 8000 <= rate <= 192000:
        raise ValueError("Unsupported sample rate. Convert to 44.1 or 48 kHz first.")
    outdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=outdir) as folder:
        tmp = Path(folder)
        encoded = tmp / f"export.{args.format}"
        command = [
            binary,
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-progress",
            "pipe:1",
            "-filter_complex_threads",
            "2",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            str(source.resolve()),
        ]
        if args.reverb and args.wet:
            room = tmp / "room.wav"
            impulse(room, rate, args.decay)
            command += ["-i", str(room)]
        command += [
            "-filter_complex",
            filter_graph(rate, args),
            "-map",
            "[out]",
            "-map_metadata",
            "0",
            "-c:a",
            FORMATS[args.format],
        ]
        if args.format == "mp3":
            command += ["-b:a", f"{args.bitrate}k"]
        if art is not None and args.format != "wav":
            command += [
                "-map",
                f"0:{art}",
                "-c:v",
                "copy",
                "-disposition:v",
                "attached_pic",
            ]
        command.append(str(encoded))
        render(command, duration / args.speed, tmp / "errors.log")
        if not encoded.stat().st_size:
            raise RuntimeError("The encoder produced an empty file.")
        # Exclusive creation also protects against another export finishing first.
        with encoded.open("rb") as data, target.open("xb") as dest:
            try:
                shutil.copyfileobj(data, dest)
                dest.flush()
            except BaseException:
                dest.close()
                target.unlink()
                raise
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?")
    parser.add_argument("--preset", choices=PRESETS, default="classic")
    parser.add_argument(
        "-o", "--output", "--output-dir", type=Path, help="Destination folder"
    )
    parser.add_argument("--format", choices=FORMATS, default="wav")
    parser.add_argument(
        "--bitrate", type=int, choices=(128, 192, 256, 320), default=192
    )
    parser.add_argument(
        "--normalize", action="store_true", help="Use dynamic level normalization"
    )
    limits = {
        "speed": (0.5, 2),
        "reverb": (0, 1),
        "decay": (0.1, 5),
        "bass": (0, 12),
        "wet": (0, 1),
        "dry": (0, 1),
    }
    for name, (low, high) in limits.items():
        parser.add_argument("--" + name, type=float, help=f"{low} to {high}")
    opts = parser.parse_args(argv)
    values = (*PRESETS[opts.preset], 0, 1, 1)
    for (key, (low, high)), default in zip(limits.items(), values, strict=True):
        value = getattr(opts, key)
        if value is None:
            setattr(opts, key, default)
        elif not low <= value <= high:
            parser.error(f"--{key} must be {low} to {high}")
    if not (opts.dry or opts.wet * opts.reverb):
        parser.error("At least one of dry or effective wet level must be positive.")
    try:
        source = opts.input or choose_file()
        if not source:
            print("Cancelled.")
            return 0
        print(f"Saved {process_audio(source, opts)}")
        return 0
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Audio error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
