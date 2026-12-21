"""Small offline integration tests using FFmpeg-generated audio."""

import array
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main


def ff(*args):
    return subprocess.check_output(
        ["ffmpeg", "-nostdin", "-loglevel", "error", *map(str, args)]
    )


def samples(path):
    return array.array("h", ff("-i", path, "-f", "s16le", "-"))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
class AudioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "गीत one.wav"
        ff(
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.5",
            "-metadata",
            "title=Song",
            "-ac",
            "2",
            self.src,
        )

    def test_presets(self):
        original = self.src.read_bytes()
        for name, (speed, wet, decay) in main.PRESETS.items():
            with self.subTest(name=name):
                self.assertEqual(main.main([str(self.src), "--preset", name]), 0)
                output = self.root / f"गीत one_{name}.wav"
                pcm = samples(output)
                self.assertGreater(max(pcm), 500)
                self.assertLessEqual(max(map(abs, pcm)), 29200)
                self.assertAlmostEqual(
                    len(pcm) / 88200, 0.5 / speed + (decay if wet else 0), delta=0.03
                )
                if wet:
                    self.assertTrue(any(pcm[round(88200 * (0.5 / speed + 0.02)) :]))
        self.assertEqual(original, self.src.read_bytes())

    def test_codecs_and_artwork(self):
        art = self.root / "cover.png"
        ff("-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", art)
        track = self.root / "music.mp3"
        ff(
            "-i",
            self.src,
            "-i",
            art,
            "-map",
            "0:a",
            "-map",
            "1:v",
            "-c:v",
            "copy",
            "-disposition:v",
            "attached_pic",
            track,
        )
        for fmt in ("mp3", "flac"):
            self.assertEqual(
                main.main(
                    [
                        str(track),
                        "--output",
                        str(self.root / "out"),
                        "--format",
                        fmt,
                        "--bitrate",
                        "320",
                        "--bass",
                        "4",
                        "--normalize",
                    ]
                ),
                0,
            )
            out = self.root / f"out/music_classic.{fmt}"
            probe = json.loads(
                subprocess.check_output(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-of",
                        "json",
                        "-show_format",
                        "-show_streams",
                        str(out),
                    ]
                )
            )
            self.assertEqual(probe["format"]["tags"]["title"], "Song")
            self.assertTrue(
                any(s["disposition"]["attached_pic"] for s in probe["streams"])
            )
            self.assertGreater(max(samples(out)), 0)
            if fmt == "mp3":
                self.assertEqual(probe["streams"][0]["bit_rate"], "320000")

    def test_flac_input_with_bitrate_options(self):
        track = self.root / "source.flac"
        ff("-i", self.src, track)
        for rate in ("128", "192", "256", "320"):
            folder = self.root / rate
            self.assertEqual(
                main.main(
                    [
                        str(track),
                        "--preset",
                        "sped-up",
                        "--format",
                        "mp3",
                        "--bitrate",
                        rate,
                        "--output",
                        str(folder),
                    ]
                ),
                0,
            )
            bit_rate = subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=bit_rate",
                    "-of",
                    "default=nw=1:nk=1",
                    str(folder / "source_sped-up.mp3"),
                ]
            )
            self.assertEqual(int(bit_rate), int(rate) * 1000)

    def test_silence(self):
        source = self.root / "space music.m4a"
        ff("-f", "lavfi", "-i", "anullsrc=d=0.4", source)
        self.assertEqual(main.main([str(source), "--normalize"]), 0)
        self.assertFalse(any(samples(self.root / "space music_classic.wav")))

    def test_only_wet_and_limiter(self):
        self.assertEqual(
            main.main(
                [
                    str(self.src),
                    "--dry",
                    "0",
                    "--wet",
                    "1",
                    "--reverb",
                    "1",
                    "--bass",
                    "12",
                ]
            ),
            0,
        )
        pcm = samples(self.root / "गीत one_classic.wav")
        self.assertGreater(max(pcm), 10)
        self.assertLessEqual(max(map(abs, pcm[:100])), 1)  # 16-bit quantization floor
        self.assertLessEqual(max(map(abs, pcm)), 29200)

    def test_invalid(self):
        with self.assertRaises(SystemExit):
            main.main(["--speed", "nan"])
        for name, content in [("empty.mp3", b""), ("bad.mp3", b"bad")]:
            (self.root / name).write_bytes(content)
        for name in ("missing", "empty.mp3", "bad.mp3"):
            self.assertEqual(main.main([str(self.root / name)]), 1)

    def test_protection(self):
        existing = self.root / "गीत one_classic.wav"
        existing.write_bytes(b"keep")
        self.assertEqual(main.main([str(self.src)]), 1)
        self.assertEqual(existing.read_bytes(), b"keep")
        with patch("shutil.which", return_value=None):
            self.assertEqual(main.main([str(self.src)]), 1)

    def test_cancel(self):
        with patch.object(main, "choose_file", side_effect=KeyboardInterrupt):
            self.assertEqual(main.main([]), 130)
