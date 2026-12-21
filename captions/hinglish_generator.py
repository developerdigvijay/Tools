"""Create Roman-script subtitles from local audio or video."""

import argparse
import gc
import logging
import sys
from importlib.util import find_spec
from pathlib import Path

from subtitles import compose

logger = logging.getLogger(__name__)
MEDIA = {
    ".mp3",
    ".wav",
    ".ogg",
    ".opus",
    ".flac",
    ".m4a",
    ".aac",
    ".mp4",
    ".mov",
    ".mkv",
    ".webm",
    ".avi",
    ".wma",
    ".m4v",
    ".m4b",
}


def pick() -> list[Path]:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as exc:
        raise RuntimeError(
            "Tkinter unavailable. Pass a media path on the command line."
        ) from exc
    try:
        root = tk.Tk()
        root.withdraw()
        try:
            return [
                Path(p)
                for p in filedialog.askopenfilenames(title="Choose audio or video")
            ]
        finally:
            root.destroy()
    except tk.TclError as exc:
        raise RuntimeError(
            "No desktop. Pass a media path on the command line."
        ) from exc


class Engine:
    """Reuse just one multilingual model across the batch."""

    def __init__(self, size: str, device: str, download: bool):
        try:
            import ctranslate2
            from faster_whisper import WhisperModel

            if find_spec("indic_transliteration") is None:
                raise ImportError("indic-transliteration is missing")
        except (ImportError, OSError) as exc:
            raise RuntimeError(f"Install requirements-hinglish.txt ({exc})") from exc
        self.factory = WhisperModel
        self.size = size
        self.download = download
        if device == "auto":
            device = "cpu"
            try:
                if size != "medium" and ctranslate2.get_cuda_device_count():
                    device = "cuda"
            except RuntimeError as exc:
                logger.warning("CUDA check failed, using CPU (%s)", exc)
        self.device = device
        self.model = None
        self.fallback = device == "cuda"

    def read(self, source: Path, language: str, width: int) -> str:
        """Use the PyAV decoder bundled with faster-whisper to avoid shared temp files."""
        from faster_whisper.audio import decode_audio

        try:
            audio = decode_audio(str(source.resolve()))
        except (ValueError, OSError, IndexError, RuntimeError) as exc:
            raise ValueError(
                "Cannot decode audio. Check the file or convert it to WAV."
            ) from exc
        if not len(audio) or not audio.any():
            raise ValueError("No audible samples")
        try:
            return self._run(audio, language, width)
        except RuntimeError as exc:
            if not self.fallback:
                raise
            logger.warning("GPU failed (%s). Retrying on CPU.", exc)
        self.device, self.fallback, self.model = "cpu", False, None
        gc.collect()
        return self._run(audio, language, width)

    def _run(self, audio, language: str, width: int) -> str:
        if self.model is None:
            print(f"Loading {self.size} on {self.device}…", flush=True)
            try:
                self.model = self.factory(
                    self.size,
                    device=self.device,
                    cpu_threads=4,
                    compute_type="int8_float16" if self.device == "cuda" else "int8",
                    local_files_only=not self.download,
                )
            except (OSError, ValueError) as exc:
                raise ValueError(
                    "Model unavailable. Check the cache or run with --allow-download "
                    "to fetch weights on first use."
                ) from exc
        print("Transcribing…", flush=True)
        segments, info = self.model.transcribe(
            audio,
            language=None if language == "auto" else language,
            task="transcribe",
            beam_size=3,
            temperature=0.0,
        )
        print(f"Language {info.language}, duration {info.duration:.1f}s")

        def progress():
            last = -10
            for segment in segments:
                percent = min(100, int(100 * segment.end / max(info.duration, 0.001)))
                if percent >= last + 10:
                    print(f"Decoded {percent}%", flush=True)
                    last = percent
                yield segment

        return compose(progress(), width)


def destination(source: Path, output: Path | None) -> Path:
    if output is None:
        return source.with_suffix(".srt")
    if output.is_dir() or output.suffix.lower() != ".srt":
        return output / source.with_suffix(".srt").name
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", nargs="*", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="SRT filename or directory")
    parser.add_argument(
        "--model", choices=["tiny", "base", "small", "medium"], default="base"
    )
    parser.add_argument(
        "--device", choices=["auto", "cpu", "cuda", "gpu"], default="auto"
    )
    parser.add_argument(
        "--language", default="hi", help="Whisper language code or auto"
    )
    parser.add_argument("--line-length", type=int, default=42)
    parser.add_argument(
        "--allow-download", action="store_true", help="Allow downloading model files"
    )
    args = parser.parse_args(argv)
    if not 10 <= args.line_length <= 100:
        parser.error("--line-length must be between 10 and 100")
    if args.model == "medium":
        logger.warning(
            "Medium is demanding on 4 GB GPUs. Auto uses CPU for this model."
        )
    try:
        sources = args.media or pick()
        if not sources:
            print("Cancelled.")
            return 0
        if (
            len(sources) > 1
            and args.output
            and args.output.suffix.lower() == ".srt"
            and not args.output.is_dir()
        ):
            parser.error("Choose an output directory for a batch")
        failures = 0
        engine = None
        for i, source in enumerate(sources, 1):
            print(f"[{i}/{len(sources)}] {source}", flush=True)
            try:
                if not source.is_file() or not source.stat().st_size:
                    raise ValueError("Missing or empty file")
                if source.suffix.lower() not in MEDIA:
                    raise ValueError("Unsupported file type")
                out = destination(source, args.output)
                if out.exists():
                    raise FileExistsError(
                        f"Already exists: {out}. Choose another --output."
                    )
                if engine is None:
                    device = "cuda" if args.device == "gpu" else args.device
                    engine = Engine(args.model, device, args.allow_download)
                content = engine.read(source, args.language, args.line_length)
                out.parent.mkdir(parents=True, exist_ok=True)
                with out.open("x", encoding="utf-8", newline="\n") as stream:
                    stream.write(content)
                print(f"Saved {out}")
            except (OSError, ValueError, RuntimeError, ImportError) as exc:
                logger.error("%s: %s", source, exc)
                failures += 1
        return int(bool(failures))
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    except RuntimeError as exc:
        logger.error("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
