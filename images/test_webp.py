"""Real Pillow conversions on tiny synthetic assets."""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import webp
from PIL import Image


class ImageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "तस्वीर 照片 1.PNG"
        Image.new("RGBA", (80, 40), (20, 30, 50, 123)).save(self.file)

    def test_lossless_and_resize(self):
        self.assertEqual(
            webp.main([str(self.file), "--lossless", "--resize", "30x30"]), 0
        )
        with Image.open(
            self.root / "converted" / self.file.with_suffix(".webp").name
        ) as result:
            self.assertEqual(result.size, (30, 15))
            self.assertEqual(result.getpixel((2, 2))[3], 123)

    def test_orientation_and_privacy(self):
        src = self.root / "test.jpg"
        exif = Image.Exif()
        exif[274] = 6
        exif[315] = "author"
        Image.new("RGB", (80, 40), "blue").save(src, exif=exif)
        for strip in (False, True):
            folder = self.root / str(strip)
            self.assertEqual(
                webp.main(
                    [str(src), "-o", str(folder)]
                    + (["--strip-metadata"] if strip else [])
                ),
                0,
            )
            with Image.open(folder / "test.webp") as view:
                self.assertEqual(view.size, (40, 80))
                self.assertNotIn(274, view.getexif())
                self.assertEqual(view.getexif().get(315), None if strip else "author")

    def test_formats(self):
        sub = self.root / "photos"
        sub.mkdir()
        for ext in ("jpg", "jpeg", "bmp", "tiff", "tif"):
            Image.new("RGB", (16, 16), "green").save(sub / ("test." + ext))
        (sub / "unknown.xyz").write_bytes(b"keep")
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(webp.main([str(self.root), "--recursive"]), 0)
        self.assertIn("Successful 6", output.getvalue())
        self.assertIn("Skipped 1", output.getvalue())
        self.assertIn("Storage saved", output.getvalue())
        self.assertEqual(
            len(list((self.root / "converted" / "photos").glob("*.webp"))), 5
        )

    def test_protection(self):
        output = self.root / self.file.with_suffix(".webp").name
        output.write_bytes(b"keep")
        self.assertEqual(
            webp.main([str(self.file), str(self.file), "-o", str(self.root)]), 0
        )
        self.assertEqual(output.read_bytes(), b"keep")
        self.assertEqual(len(list(self.root.glob("*.webp"))), 2)

    def test_errors_continue(self):
        (self.root / "empty.jpg").touch()
        (self.root / "bad.png").write_bytes(b"bad")
        self.assertEqual(webp.main([str(self.root), str(self.root / "missing")]), 1)
        self.assertEqual(len(list((self.root / "converted").iterdir())), 1)

    def test_permission_error(self):
        with patch.object(Path, "mkdir", side_effect=PermissionError("private")):
            self.assertEqual(webp.main([str(self.file)]), 1)

    def test_incorrect_options(self):
        for args in (["--quality", "101"], ["--resize", "0x4"]):
            with self.assertRaises(SystemExit):
                webp.main(args)

    def test_cancellation(self):
        with patch.object(webp, "choose", return_value=[]):
            self.assertEqual(webp.main([]), 0)
        with patch.object(webp, "choose", side_effect=KeyboardInterrupt):
            self.assertEqual(webp.main([]), 130)
