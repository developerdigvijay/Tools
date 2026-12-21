"""Run from captions with python -m unittest -v test_hinglish."""

import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace as Record
from unittest.mock import patch

import hinglish_generator as cli
from subtitles import compose, hinglish, timestamp


def segment(start=0, end=1, text="मेरी music"):
    return Record(start=start, end=end, text=text)


class SubtitleTests(unittest.TestCase):
    def test_romanize_only_hindi(self):
        self.assertEqual(
            hinglish("नमस्ते, कैसे हो? Hello World! १२"),
            "namaste, kaise ho? Hello World! 12",
        )

    def test_mixed_sentence(self):
        self.assertEqual(
            hinglish("मैं तुमसे प्यार करता हूँ। I love you."),
            "main tumse pyaar karta hoon. I love you.",
        )
        self.assertEqual(hinglish("कहाँ ख़ुशी"), "kahan khushi")

    def test_timestamps(self):
        self.assertEqual(timestamp(3600012), "01:00:00,012")
        srt = compose([segment(end=1.235), segment(1, 2)], 20)
        self.assertIn("00:00:01,235 --> 00:00:02,000", srt)

    def test_wrap(self):
        blocks = (
            compose([segment(text="a long line of words " * 6)], 12)
            .strip()
            .split("\n\n")
        )
        self.assertGreater(len(blocks), 1)
        for block in blocks:
            lines = block.splitlines()[2:]
            self.assertLessEqual(len(lines), 2)
            self.assertTrue(all(len(line) <= 12 for line in lines))

    def test_no_bad_cues(self):
        for segments in (
            [],
            [segment(end=-1)],
            [segment(end=float("nan"))],
            [segment(text=" ")],
        ):
            with self.assertRaises(ValueError):
                compose(segments, 42)

    def test_cancel(self):
        with patch.object(cli, "pick", side_effect=KeyboardInterrupt):
            self.assertEqual(cli.main([]), 130)
        with patch.object(cli, "pick", return_value=[]):
            self.assertEqual(cli.main([]), 0)

    def test_arguments(self):
        with self.assertRaises(SystemExit):
            cli.main(["--line-length", "0"])

    def test_missing_dependency(self):
        with (
            patch.object(cli, "find_spec", return_value=None),
            self.assertRaisesRegex(RuntimeError, "requirements"),
        ):
            cli.Engine("base", "cpu", False)

    def test_bad_files(self):
        with tempfile.TemporaryDirectory() as d:
            for name, content in [
                ("empty.wav", b""),
                ("fake.wav", b"bad"),
                ("foo.txt", b"x"),
            ]:
                (Path(d) / name).write_bytes(content)
            with patch("faster_whisper.WhisperModel") as factory:
                self.assertEqual(
                    cli.main(
                        [
                            str(Path(d) / n)
                            for n in ["missing.mp3", "empty.wav", "fake.wav", "foo.txt"]
                        ]
                    ),
                    1,
                )
                factory.assert_not_called()

    @patch("faster_whisper.WhisperModel")
    def test_batch_with_real_decoder(self, factory):
        factory.return_value.transcribe.return_value = (
            [segment()],
            Record(language="hi", duration=1),
        )
        with tempfile.TemporaryDirectory() as d:
            files = [Path(d) / name for name in ("दुनिया 1.wav", "two.wav")]
            for path in files:
                with wave.open(str(path), "wb") as stream:
                    stream.setparams((1, 2, 16000, 0, "NONE", ""))
                    stream.writeframes(b"\x10\x10" * 16000)
            args = [
                *map(str, files),
                "--device",
                "cpu",
                "--output",
                str(Path(d) / "subtitles"),
            ]
            self.assertEqual(cli.main(args), 0)
            self.assertEqual(factory.call_count, 1)
            self.assertTrue(factory.call_args.kwargs["local_files_only"])
            saved = Path(d) / "subtitles" / "दुनिया 1.srt"
            self.assertIn("meri music", saved.read_text(encoding="utf-8"))
            self.assertEqual(cli.main(args), 1)
            self.assertEqual(factory.call_count, 1)
            self.assertEqual(
                cli.destination(files[0], None), files[0].with_suffix(".srt")
            )

    @patch("faster_whisper.WhisperModel")
    def test_gpu_fallback(self, factory):
        with patch("faster_whisper.audio.decode_audio") as audio:
            factory.return_value.transcribe.side_effect = [
                RuntimeError("GPU unavailable"),
                ([segment()], Record(language="hi", duration=1)),
            ]
            audio.return_value.__len__.return_value = 3
            engine = cli.Engine("tiny", "cuda", False)
            self.assertIn("meri music", engine.read(Path("dummy"), "auto", 42))
            self.assertEqual(engine.device, "cpu")
