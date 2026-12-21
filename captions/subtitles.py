"""Romanize Hindi words and build checked, non-overlapping SubRip cues."""

import math
import re
import textwrap
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache

# Apply exceptions to whole words only. Never translate Latin text.
WORDS = {
    "मैं": "main",
    "में": "mein",
    "है": "hai",
    "हैं": "hain",
    "हूँ": "hoon",
    "हूं": "hoon",
    "नहीं": "nahi",
    "और": "aur",
    "एक": "ek",
    "क्या": "kya",
    "तुम": "tum",
    "मुझे": "mujhe",
    "तुम्हें": "tumhe",
    "प्यार": "pyaar",
    "दिल": "dil",
    "मेरी": "meri",
    "मेरा": "mera",
    "की": "ki",
    "लिए": "liye",
    "भी": "bhi",
    "क्यों": "kyun",
    "वो": "wo",
    "ये": "ye",
    "यह": "yeh",
    "हिंदी": "hindi",
    "हिन्दी": "hindi",
    "अच्छा": "achha",
    "चलो": "chalo",
    "नमस्ते": "namaste",
    "दोस्त": "dost",
    "दुनिया": "duniya",
    "से": "se",
    "तुमसे": "tumse",
    "ज़िंदगी": "zindagi",
    "कहाँ": "kahan",
    "यहाँ": "yahan",
    "वहाँ": "wahan",
    "चाँद": "chaand",
    "चाँदनी": "chaandni",
    "खूबसूरत": "khoobsurat",
    "ठीक": "theek",
    "लड़का": "ladka",
    "लड़की": "ladki",
    "चाहता": "chahta",
    "चाहती": "chahti",
    "चाहिए": "chahiye",
}
DEVANAGARI = re.compile(r"[\u0900-\u0963\u0970-\u097f]+")
DIGITS = str.maketrans("०१२३४५६७८९।॥", "0123456789..")


@lru_cache(maxsize=4096)
def roman_word(word: str) -> str:
    if word in WORDS:
        return WORDS[word]
    from indic_transliteration import sanscript
    from indic_transliteration.sanscript import transliterate

    roman = transliterate(word, sanscript.DEVANAGARI, sanscript.IAST)
    for old, new in (
        ("ā", "aa"),
        ("ī", "i"),
        ("ū", "oo"),
        ("ṛ", "ri"),
        ("ṭ", "t"),
        ("ḍ", "d"),
        ("ṇ", "n"),
        ("ṅ", "n"),
        ("ñ", "n"),
        ("ś", "sh"),
        ("ṣ", "sh"),
        ("ṃ", "n"),
        ("ṁ", "n"),
        ("ḥ", "h"),
        ("ch", "chh"),
        ("ḷ", "l"),
    ):
        roman = roman.replace(old, new)
    roman = re.sub(r"c(?!h)", "ch", roman)
    roman = "".join(
        c for c in unicodedata.normalize("NFD", roman) if not unicodedata.combining(c)
    )
    roman = roman.replace("~", "n")
    # In common inflected forms, karataa becomes karta and sunanaa becomes sunna.
    roman = re.sub(r"([aeiou][^aeiou])a(?=[tn](?:aa|i|e)$)", r"\1", roman)
    if len(roman) > 2:
        roman = re.sub(r"(?<=[^aeiou])a$", "", roman)
    return re.sub(r"aa$", "a", roman) if len(roman) > 3 else roman


def hinglish(text: str) -> str:
    return DEVANAGARI.sub(lambda m: roman_word(m[0]), text.translate(DIGITS))


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    text: str


def timestamp(ms: int) -> str:
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def compose(segments: Iterable, width: int) -> str:
    """Split long segments into two-line cues, interpolating within their timestamps."""
    cues: list[Cue] = []
    for segment in segments:
        text = " ".join(hinglish(segment.text).split())
        if not text:
            continue
        if not all(math.isfinite(v) for v in (segment.start, segment.end)):
            raise ValueError("Invalid timestamp")
        start = max(cues[-1].end if cues else 0, round(segment.start * 1000))
        end = round(segment.end * 1000)
        lines = textwrap.wrap(text, width, break_on_hyphens=False)
        parts = ["\n".join(lines[i : i + 2]) for i in range(0, len(lines), 2)]
        if end - start < len(parts):
            raise ValueError(
                "Speech timestamps overlap completely or have zero duration"
            )
        for i, part in enumerate(parts):
            cues.append(
                Cue(
                    start + i * (end - start) // len(parts),
                    start + (i + 1) * (end - start) // len(parts),
                    part,
                )
            )
    if not cues:
        raise ValueError("No speech detected")
    blocks = []
    for i, cue in enumerate(cues, 1):
        if cue.end <= cue.start or (i > 1 and cue.start < cues[i - 2].end):
            raise ValueError("Invalid cue order")
        if not cue.text.strip() or any(
            len(line) > width for line in cue.text.splitlines()
        ):
            raise ValueError("Invalid subtitle text")
        blocks.append(
            f"{i}\n{timestamp(cue.start)} --> {timestamp(cue.end)}\n{cue.text}\n\n"
        )
    return "".join(blocks)
