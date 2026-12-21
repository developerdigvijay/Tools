"""Offline distribution record and export tests."""

import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import package_size_checker as checker


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "फ़ाइल one").write_bytes(b"abc")
        (self.root / "second").write_bytes(b"x" * 2048)

    def dist(self, name, files):
        return SimpleNamespace(
            read_text=lambda name: None,
            files=files,
            version="1.0",
            metadata={"Name": name},
            locate_file=lambda f: self.root / f,
        )

    def test_size_order_and_shared(self):
        total, rows = checker.inventory(
            [
                self.dist("B", ["second", "फ़ाइल one"]),
                self.dist("A", ["फ़ाइल one", "फ़ाइल one"]),
            ]
        )
        self.assertEqual(total, 2)
        self.assertEqual(
            [(r.name, r.bytes, r.shared) for r in rows], [("B", 2048, 1), ("A", 3, 0)]
        )

    def test_incomplete(self):
        _, rows = checker.inventory(
            [
                self.dist("A", None),
                self.dist("B", ["फ़ाइल one", "not here"]),
                self.dist("C", ["missing"]),
            ]
        )
        self.assertEqual(rows[0].bytes, 3)
        self.assertIn("partial", rows[0].status)
        self.assertEqual([r.status for r in rows[1:]], ["unavailable", "unavailable"])

    def test_real_record_with_missing_path_and_comma(self):
        info = self.root / "example-1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(
            "Name: example\nVersion: 1.0\n", encoding="utf-8"
        )
        (self.root / "a,b.txt").write_bytes(b"test")
        (info / "RECORD").write_text('"a,b.txt",,4\ngone.py,,12\n', encoding="utf-8")
        _, rows = checker.inventory(
            checker.metadata.distributions(path=[str(self.root)])
        )
        self.assertEqual(rows[0].bytes, 4)
        self.assertEqual(rows[0].status, "partial (1 missing)")

    def test_permissions(self):
        with patch.object(Path, "stat", side_effect=PermissionError):
            _, rows = checker.inventory([self.dist("A", ["second"])])
        self.assertIsNone(rows[0].bytes)
        self.assertEqual(rows[0].missing, 1)

    def test_format(self):
        self.assertEqual(checker.human(1024), "1.00 KB")
        self.assertEqual(checker.human(1024**3), "1.00 GB")
        self.assertEqual(checker.human(None), "n/a")

    def test_filter_and_exports(self):
        with patch.object(
            checker.metadata,
            "distributions",
            return_value=[
                self.dist("one.two", ["second"]),
                self.dist("other", ["फ़ाइल one"]),
            ],
        ):
            for fmt in ("json", "csv"):
                path = self.root / f"size report.{fmt}"
                with redirect_stdout(io.StringIO()) as stream:
                    self.assertEqual(
                        checker.main(["--top", "1", "--export", fmt, "-o", str(path)]),
                        0,
                    )
                self.assertIn("Installed 2", stream.getvalue())
                text = path.read_text(encoding="utf-8")
                rows = (
                    json.loads(text)
                    if fmt == "json"
                    else list(csv.DictReader(text.splitlines()))
                )
                self.assertEqual(len(rows), 1)
                self.assertEqual(int(rows[0]["bytes"]), 2048)
                self.assertEqual(checker.main(["--export", fmt, "-o", str(path)]), 1)
                self.assertEqual(path.read_text(encoding="utf-8"), text)
            self.assertEqual(checker.main(["--package", "ONE_two"]), 0)
            self.assertEqual(checker.main(["--package", "missing"]), 1)

    def test_cancel_and_invalid(self):
        with patch.object(
            checker.metadata, "distributions", side_effect=KeyboardInterrupt
        ):
            self.assertEqual(checker.main([]), 130)
        with self.assertRaises(SystemExit):
            checker.main(["--top", "-1"])
