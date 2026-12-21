"""Interactive, streamed and file output tests."""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import loop


class RepeaterTests(unittest.TestCase):
    def test_prompt_retries(self):
        with (
            patch("builtins.input", side_effect=["Hi", "-1", "bad", "2"]),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(loop.main([]), 0)
        self.assertEqual(output.getvalue(), "Hi\nHi\n")

    def test_separator_number_delay(self):
        with patch("time.sleep") as sleep, redirect_stdout(io.StringIO()) as output:
            self.assertEqual(
                loop.main(
                    [
                        "--text",
                        "🙂",
                        "--count",
                        "3",
                        "--separator",
                        " · ",
                        "--number",
                        "--delay",
                        "0.1",
                    ]
                ),
                0,
            )
        self.assertEqual(output.getvalue(), "1. 🙂 · 2. 🙂 · 3. 🙂\n")
        self.assertEqual(sleep.call_count, 2)

    def test_txt(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test folder" / "मेरा output.txt"
            args = [
                "--text",
                "😀 नमस्ते",
                "--count",
                "2",
                "--output",
                str(path),
                "--separator",
                r"\t",
            ]
            self.assertEqual(loop.main(args), 0)
            self.assertEqual(loop.main(args), 1)
            self.assertEqual(path.read_text(encoding="utf-8"), "😀 नमस्ते\t😀 नमस्ते\n")

    def test_limits(self):
        for value in ("0", "-1", "1.5", "10001", "NaN"):
            with self.assertRaises(loop.argparse.ArgumentTypeError):
                loop.repeat_count(value)
        self.assertEqual(loop.repeat_count("10000"), 10000)
        for args in (["--delay", "inf"], ["--text", " "], ["-o", "bad.csv"]):
            with self.assertRaises(SystemExit):
                loop.main(args)

    def test_cancel(self):
        with (
            patch("time.sleep", side_effect=KeyboardInterrupt),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(
                loop.main(["--text", "hi", "--count", "4", "--delay", "1"]), 130
            )
        self.assertEqual(output.getvalue(), "hi")

    def test_write_denied(self):
        with patch.object(Path, "open", side_effect=PermissionError("blocked")):
            self.assertEqual(
                loop.main(["--text", "hi", "--count", "4", "-o", "file.txt"]), 1
            )

    def test_streaming(self):
        class Sink:
            length = 0

            def write(self, value):
                if len(value) > 2:
                    raise AssertionError("Output was buffered")
                self.length += len(value)

        sink = Sink()
        loop.write_repetitions(sink, "hi", 10_000, " ", False, 0)
        self.assertEqual(sink.length, 30000)
