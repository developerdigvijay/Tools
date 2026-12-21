"""Convert still images to WebP, keeping the originals intact."""

import argparse
import sys
import time
import warnings
from dataclasses import dataclass
from pathlib import Path

TYPES = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".bmp": "BMP",
    ".tif": "TIFF",
    ".tiff": "TIFF",
}


def choose(folder: bool) -> list[Path]:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox
    except ImportError as exc:
        raise RuntimeError("Install Tk or provide image paths.") from exc
    try:
        root = tk.Tk()
        root.withdraw()
        try:
            if not folder:
                folder = messagebox.askyesnocancel(
                    "Convert to WebP",
                    "Choose a folder?\nYes for a folder, No for image files.",
                )
                if folder is None:
                    return []
            if folder:
                name = filedialog.askdirectory(title="Choose an image folder")
                return [Path(name)] if name else []
            return [Path(p) for p in filedialog.askopenfilenames(title="Choose images")]
        finally:
            root.destroy()
    except tk.TclError as exc:
        raise RuntimeError(
            "No desktop. Pass image or directory paths instead."
        ) from exc


def bounds(value: str) -> tuple[int, int]:
    try:
        numbers = [int(part) for part in value.lower().split("x")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use a dimension or WIDTHxHEIGHT.") from exc
    if len(numbers) not in {1, 2} or not all(1 <= n <= 16383 for n in numbers):
        raise argparse.ArgumentTypeError("Dimensions must be between 1 and 16383.")
    return numbers[0], numbers[-1]


def convert(source: Path, folder: Path, opts: argparse.Namespace) -> tuple[Path, int]:
    """Correct orientation before resizing. Open the final name exclusively."""
    from PIL import Image, ImageOps

    with Image.open(source, formats=[TYPES[source.suffix.lower()]]) as original:
        if getattr(original, "n_frames", 1) > 1:
            raise ValueError("Multi-frame images are skipped to avoid losing frames")
        image = ImageOps.exif_transpose(original)
        options = {"quality": opts.quality, "lossless": opts.lossless, "method": 4}
        if not opts.strip_metadata:
            for key in ("icc_profile", "xmp"):
                if image.info.get(key) and not (
                    key == "icc_profile" and image.mode == "CMYK"
                ):
                    options[key] = image.info[key]
            if image.getexif():
                options["exif"] = image.getexif().tobytes()
        alpha = image.has_transparency_data
        image = image.convert("RGBA" if alpha else "RGB")
        if opts.resize:
            image.thumbnail(opts.resize, Image.Resampling.LANCZOS)
        if max(image.size) > 16383:
            raise ValueError("Image exceeds WebP dimensions. Use --resize.")
        folder.mkdir(parents=True, exist_ok=True)
        index = 1
        while True:
            suffix = "" if index == 1 else f" ({index})"
            target = folder / f"{source.stem}{suffix}.webp"
            try:
                handle = target.open("xb")
                break
            except FileExistsError:
                index += 1
        try:
            with handle:
                image.save(handle, format="WEBP", **options)
                size = handle.tell()
        except BaseException:
            target.unlink()
            raise
        return target, size


@dataclass
class Summary:
    successful: int = 0
    failed: int = 0
    skipped: int = 0
    original: int = 0
    converted: int = 0

    def report(self, seconds: float) -> None:
        saved = self.original - self.converted
        percent = 100 * saved / self.original if self.original else 0
        print(
            f"\nProcessed {self.successful + self.failed} | Successful {self.successful} | Failed {self.failed} | Skipped {self.skipped}"
        )
        print(f"Original {self.original:,} bytes | Converted {self.converted:,} bytes")
        print(f"Storage saved {saved:,} bytes ({percent:.1f}%) | Time {seconds:.2f}s")


def process(paths: list[Path], opts: argparse.Namespace) -> Summary:
    from PIL import Image

    totals = Summary()
    seen = set()

    def report_error(error: OSError) -> None:
        print(f"Cannot read folder: {error}", file=sys.stderr)
        totals.failed += 1

    def candidates():
        for path in paths:
            if not path.is_dir():
                yield path, opts.output or path.parent / "converted"
                continue
            default = (path.parent if path.name == "originals" else path) / "converted"
            target = opts.output or default
            for root, dirs, names in path.walk(on_error=report_error):
                dirs[:] = sorted(
                    d
                    for d in dirs
                    if opts.recursive
                    and (root / d).resolve() != target.resolve()
                    and not (root / d).is_junction()
                )
                for name in sorted(names):
                    yield root / name, target / root.relative_to(path)

    for source, folder in candidates():
        try:
            if not source.is_file() or source.is_symlink():
                raise ValueError("Missing, inaccessible or linked file")
            key = source.resolve()
            if key in seen or source.suffix.lower() not in TYPES:
                print(f"Skipped {source} (duplicate or unsupported type)")
                totals.skipped += 1
                continue
            seen.add(key)
            size = source.stat().st_size
            if not size:
                raise ValueError("Empty file")
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                target, outsize = convert(source, folder, opts)
            totals.successful += 1
            totals.original += size
            totals.converted += outsize
            print(
                f"[{totals.successful + totals.failed}] {source} -> {target}",
                flush=True,
            )
        except (
            OSError,
            ValueError,
            SyntaxError,
            OverflowError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ) as exc:
            totals.failed += 1
            print(f"Failed {source}: {exc}", file=sys.stderr)
    return totals


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="*")
    parser.add_argument("--folder", action="store_true", help="Open the folder chooser")
    parser.add_argument(
        "--quality", type=int, default=85, help="WebP quality, 1 to 100"
    )
    parser.add_argument("--lossless", action="store_true")
    parser.add_argument(
        "--resize", type=bounds, help="Maximum side or WIDTHxHEIGHT, no upscaling"
    )
    parser.add_argument("--strip-metadata", "--remove-metadata", action="store_true")
    parser.add_argument("--recursive", action="store_true")
    parser.add_argument("--output", "-o", type=Path)
    opts = parser.parse_args(argv)
    if not 1 <= opts.quality <= 100:
        parser.error("Quality must be 1 to 100.")
    if opts.inputs and opts.folder:
        parser.error("Use paths or --folder separately.")
    try:
        from PIL import features

        if not features.check("webp"):
            raise RuntimeError("Install a Pillow build with WebP support.")
        paths = opts.inputs or choose(opts.folder)
        if not paths:
            print("Cancelled.")
            return 0
        start = time.perf_counter()
        totals = process(paths, opts)
        totals.report(time.perf_counter() - start)
        return int(bool(totals.failed or not totals.successful))
    except ImportError as exc:
        print(
            f"Install Pillow with python -m pip install -r requirements.txt ({exc})",
            file=sys.stderr,
        )
        return 1
    except (OSError, RuntimeError) as exc:
        print(f"Conversion error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
