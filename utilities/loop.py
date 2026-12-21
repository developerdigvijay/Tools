"""Repeat text in the terminal or stream it to a new local TXT file."""

import argparse
import math
import sys
import time
from pathlib import Path
from typing import TextIO

LIMIT = 10_000


def repeat_count(value: str) -> int:
    try:
        count = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Enter a whole number.") from exc
    if not 1 <= count <= LIMIT:
        raise argparse.ArgumentTypeError(f"Count must be between 1 and {LIMIT:,}.")
    return count


def prompt_count() -> int:
    while True:
        try:
            return repeat_count(input("Repeat count (1–10,000): "))
        except argparse.ArgumentTypeError as exc:
            print(exc, file=sys.stderr)


def write_repetitions(
    stream: TextIO, text: str, count: int, separator: str, number: bool, delay: float
) -> None:
    """Write each item immediately. Never build the full repeated string."""
    for index in range(1, count + 1):
        if index > 1:
            if delay:
                time.sleep(delay)
            stream.write(separator)
        if number:
            stream.write(f"{index}. ")
        stream.write(text)
        if delay:
            stream.flush()
    stream.write("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", help="Text or emoji to repeat")
    parser.add_argument("--count", type=repeat_count, help="1 to 10,000")
    parser.add_argument(
        "--separator", default="\n", help=r"Literal separator or \n or \t"
    )
    parser.add_argument(
        "--number", "--numbered", action="store_true", help="Prefix items with numbers"
    )
    parser.add_argument("--delay", type=float, default=0, help="Seconds between items")
    parser.add_argument(
        "--output", "-o", type=Path, help="Path for a new UTF-8 TXT file"
    )
    opts = parser.parse_args(argv)
    if not math.isfinite(opts.delay) or not 0 <= opts.delay <= 86400:
        parser.error("Delay must be a finite value between 0 and 86400 seconds.")
    if opts.output and opts.output.suffix.lower() != ".txt":
        parser.error("Output must be a .txt file.")
    try:
        text = opts.text if opts.text is not None else input("Text to repeat: ")
        if not text.strip():
            parser.error("Text cannot be empty.")
        count = opts.count if opts.count is not None else prompt_count()
        separator = {r"\n": "\n", r"\t": "\t"}.get(opts.separator, opts.separator)
        args = (text, count, separator, opts.number, opts.delay)
        if opts.output:
            opts.output.parent.mkdir(parents=True, exist_ok=True)
            with opts.output.open("x", encoding="utf-8", newline="\n") as stream:
                write_repetitions(stream, *args)
            print(f"Saved {opts.output}")
        else:
            write_repetitions(sys.stdout, *args)
        return 0
    except KeyboardInterrupt, EOFError:
        print("\nCancelled. Any partial output remains available.", file=sys.stderr)
        return 130
    except FileExistsError:
        print("File already exists. Choose another output name.", file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as exc:
        print(f"Output failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
