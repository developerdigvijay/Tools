"""Measure recorded files in the active Python environment without importing packages."""

import argparse
import csv
import io
import json
import re
import stat
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from importlib import metadata
from pathlib import Path


@dataclass
class Measurement:
    name: str
    version: str
    bytes: int | None = None
    missing: int = 0
    shared: int = 0

    @property
    def status(self) -> str:
        if self.bytes is None:
            return "unavailable"
        notes = []
        if self.missing:
            notes.append(f"partial ({self.missing} missing)")
        if self.shared:
            notes.append(f"{self.shared} shared")
        return ", ".join(notes) or "complete"


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def human(size: int | None) -> str:
    if size is None:
        return "n/a"
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} B" if unit == "B" else f"{value:.2f} {unit}"
        value /= 1024
    raise ValueError("Unknown unit")


def measure(dist: metadata.Distribution, row: Measurement, seen: set) -> None:
    """Count logical file lengths once. Ignore duplicate records in the same package."""
    try:
        # On Python 3.14 dist.files filters out missing paths, which would
        # incorrectly make an incomplete installation look complete.
        records = dist.read_text("RECORD")
        if records is None:
            files = dist.files
        else:
            files = []
            for fields in csv.reader(io.StringIO(records), strict=True):
                if fields and fields[0]:
                    files.append(fields[0])
                else:
                    row.missing += 1
    except (OSError, UnicodeError, ValueError, TypeError, csv.Error) as exc:
        print(f"{row.name}: unreadable file records ({exc})", file=sys.stderr)
        return
    if not files:
        return
    local = set()
    for record in files:
        try:
            path = Path(dist.locate_file(record))
            info = path.stat()
            if not stat.S_ISREG(info.st_mode):
                row.missing += 1
                continue
            key = (info.st_dev, info.st_ino) if info.st_ino else path.resolve()
        except ValueError, OSError, TypeError:
            row.missing += 1
            continue
        if key in local:
            continue
        local.add(key)
        if row.bytes is None:
            row.bytes = 0
        if key in seen:
            row.shared += 1
        else:
            row.bytes += info.st_size
            seen.add(key)


def inventory(
    distributions: Iterable[metadata.Distribution], package: str | None = None
) -> tuple[int, list[Measurement]]:
    entries = []
    count = 0
    for dist in distributions:
        count += 1
        try:
            name = dist.metadata.get("Name") or "(unknown)"
            version = dist.version or "?"
        except (OSError, ValueError, UnicodeError) as exc:
            print(f"Unreadable distribution metadata: {exc}", file=sys.stderr)
            name, version = "(unknown)", "?"
        if package is None or normalize(name) == normalize(package):
            entries.append((Measurement(name, version), dist))
    entries.sort(key=lambda item: normalize(item[0].name))
    seen = set()
    for row, dist in entries:
        measure(dist, row, seen)
    rows = [row for row, _ in entries]
    rows.sort(key=lambda row: (row.bytes is None, -(row.bytes or 0)))
    return count, rows


def export(rows: list[Measurement], target: Path, fmt: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    data = [{**asdict(row), "status": row.status} for row in rows]
    with target.open("x", encoding="utf-8", newline="") as output:
        if fmt == "json":
            json.dump(data, output, indent=2, ensure_ascii=False)
            output.write("\n")
        else:
            writer = csv.DictWriter(
                output,
                fieldnames=["name", "version", "bytes", "missing", "shared", "status"],
            )
            writer.writeheader()
            writer.writerows(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=int, help="Show the largest N distributions")
    parser.add_argument(
        "--package", help="Exact package name, ignoring case and separator spelling"
    )
    parser.add_argument("--export", choices=("csv", "json"))
    parser.add_argument("--output", "-o", type=Path, help="New report path")
    opts = parser.parse_args(argv)
    if opts.top is not None and opts.top < 1:
        parser.error("--top must be positive")
    if opts.output and not opts.export:
        parser.error("Choose --export csv or --export json.")
    try:
        count, rows = inventory(metadata.distributions(), opts.package)
        if opts.package is not None and not rows:
            print(f"No installed package named {opts.package}.", file=sys.stderr)
            return 1
        shown = rows[: opts.top]
        width = max([len(row.name) for row in shown] + [7])
        versions = max([len(row.version) for row in shown] + [7])
        print(f"{'Package':<{width}}  {'Version':<{versions}}  {'Size':>12}")
        for row in shown:
            note = "" if row.status == "complete" else f"  {row.status}"
            print(
                f"{row.name:<{width}}  {row.version:<{versions}}  {human(row.bytes):>12}{note}"
            )
        total = sum(row.bytes or 0 for row in rows)
        label = "Matched" if opts.package else "Measured"
        incomplete = sum(row.bytes is None or row.missing > 0 for row in rows)
        print(f"\nInstalled {count} | {label} {human(total)} | Incomplete {incomplete}")
        if opts.export:
            target = opts.output or Path(f"package_sizes.{opts.export}")
            export(shown, target, opts.export)
            print(f"Saved {target}")
        return 0
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    except (OSError, UnicodeError, csv.Error) as exc:
        print(f"Report failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
