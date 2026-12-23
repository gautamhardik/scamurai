"""One text normaliser for matching: disguises are removed here, before any rule or extractor runs."""

from __future__ import annotations

import re
import unicodedata

# Cyrillic/Greek letters that render like Latin ones.
CONFUSABLES = str.maketrans({
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p", "с": "c", "т": "t", "у": "y",
    "х": "x", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "ɡ": "g", "ո": "n", "ο": "o", "α": "a", "ν": "v", "κ": "k",
    "τ": "t", "ρ": "p", "ι": "i",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "У": "Y",
    "Х": "X", "І": "I", "Ѕ": "S", "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M",
    "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Χ": "X",
})
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "5": "s"})
_LEET_DIGIT = re.compile(r"(?<!\d)[0135](?=[A-Za-z])")
_WORD = re.compile(r"\w+")


def _invisible(ch: str) -> bool:
    """Zero-width and direction marks, variation selectors, keycap enclosures, stray accents."""
    return unicodedata.category(ch) == "Cf" or "\ufe00" <= ch <= "\ufe0f" or ch == "\u20e3" or "\u0300" <= ch <= "\u036f"


def strip_invisible(text: str) -> str:
    text = text.encode("utf-8", "replace").decode("utf-8")  # a lone surrogate can't be encoded later
    return "".join(ch for ch in text if not _invisible(ch))


def _ascii_digit(ch: str) -> str:
    value = unicodedata.decimal(ch, None)
    return ch if value is None else str(value)


def clean(text: str) -> str:
    """Full-width and Devanagari digits to ASCII, invisible characters removed, control characters blanked."""
    text = unicodedata.normalize("NFKC", text.encode("utf-8", "replace").decode("utf-8"))
    return "".join(
        " " if unicodedata.category(ch) == "Cc" and ch not in "\n\t" else _ascii_digit(ch)
        for ch in text if not _invisible(ch)
    )


def same_length_view(text: str) -> str:
    """Character-for-character simplification, so a match found here can be cut out of `text`."""
    out = []
    for ch in text:
        simple = unicodedata.normalize("NFKC", ch)
        out.append(_ascii_digit(simple if len(simple) == 1 else ch))
    return "".join(out).translate(CONFUSABLES)


def fold(text: str) -> str:
    """For keyword matching only (same length as `text`): look-alike letters and "0TP"-style swaps."""
    def word(m: re.Match[str]) -> str:
        w = m.group(0)
        # a word with no Latin letter is translated only if every letter in it is a look-alike ("ОТР")
        if not re.search(r"[A-Za-z]", w) and not all(ord(c) in CONFUSABLES for c in w):
            return w
        w = w.translate(CONFUSABLES)
        return _LEET_DIGIT.sub(lambda d: d.group(0).translate(_LEET), w)

    return _WORD.sub(word, text)
