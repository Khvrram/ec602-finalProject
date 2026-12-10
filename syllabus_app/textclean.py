"""Shared page-text clean-up for deadline and class-schedule extraction.

Browser print stamps, URLs, markdown wrappers, invisible characters and leader dots describe
the file, not the course, and must never become dates or titles.
"""

import re
import unicodedata

INVISIBLE = dict.fromkeys(map(ord, "​‌‍⁠﻿­"))
CONTROL = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|[\x00-\x08\x0b-\x1f\x7f]")
STAMP = re.compile(r"^\s*\d{1,2}/\d{1,2}/\d{2,4},?\s+\d{1,2}:\d{2}(?::\d{2})?\s*(?:[AaPp]\.?[Mm]\.?)?(?=\s|$)")
PRINTED = re.compile(r"^\s*printed\b(?:\s+(?:on|at|from|by)\b|\s+\d)", re.IGNORECASE)
PAGE_COUNTER = re.compile(r"^\s*page\s+\d+(?:\s*(?:of|/)\s*\d+)?\s*$", re.IGNORECASE)
LINK = re.compile(r"\[([^\]\n]*)\]\((?:[^)\s]*)\)")
URL = re.compile(r"(?:https?://|www\.|mailto:)[^\s)>\]]+", re.IGNORECASE)
BARE_DOMAIN = re.compile(
    r"(?<![\w@.])(?:[A-Za-z0-9-]+\.)+(?:edu|com|org|net|gov|io|us|uk|ca|info)\b(?:/\S*)?", re.IGNORECASE
)
EMAIL = re.compile(r"\S+@\S+\.\S+")
TRAILING_PAGE_COUNT = re.compile(r"\s+\d{1,3}/\d{1,3}\s*$")
LEADER_DOTS = re.compile(r"(?:\s?\.){3,}\s*")
GUTTER = re.compile(r"(?<=\S)(?: {3,}|\t+)(?=\S)")
ABBREVIATIONS = {
    "mon",
    "tue",
    "tues",
    "wed",
    "thu",
    "thur",
    "thurs",
    "fri",
    "sat",
    "sun",
    "jan",
    "feb",
    "mar",
    "apr",
    "jun",
    "jul",
    "aug",
    "sep",
    "sept",
    "oct",
    "nov",
    "dec",
    "dr",
    "prof",
    "mr",
    "mrs",
    "ms",
    "no",
    "fig",
    "vs",
    "etc",
    "st",
    "ch",
    "sec",
    "pp",
    "approx",
    "ex",
    "eg",
    "ie",
    "al",
}
URL_FRAGMENT = re.compile(
    r"[^\s,;]*(?:://|\bwww\.|\.(?:aspx?|html?|php|jsp|pdf|edu|com|org|net|gov)\b)[^\s,;]*", re.IGNORECASE
)
SENTENCE_END = re.compile(r"([A-Za-z]*)([.!?])(\s+)(?=[A-Z\"'(\[])")


def normalize(text: str) -> str:
    """NFKC, invisible characters and terminal escapes removed, line endings unified."""
    text = unicodedata.normalize("NFKC", text).translate(INVISIBLE)
    return CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n"))


def is_print_metadata(line: str) -> bool:
    """True for a browser print stamp alone, a `Printed <when>` footer or `Page N of M`."""
    stripped = STAMP.sub("", line, count=1) if STAMP.match(line) else line
    if not stripped.strip():
        return True
    return bool(PRINTED.match(stripped) or PAGE_COUNTER.match(stripped))


def strip_markup(line: str) -> str:
    """Keep link text, drop markdown emphasis, URLs and bare domains."""
    line = LINK.sub(r"\1", line)
    line = re.sub(r"\*+|~~|`", "", line)
    line = re.sub(r"(?<![A-Za-z0-9])_+|_+(?![A-Za-z0-9])", "", line)
    had_url = bool(URL.search(line) or BARE_DOMAIN.search(line))
    line = EMAIL.sub(" ", URL.sub(" ", line))
    line = BARE_DOMAIN.sub(" ", line)
    line = re.sub(r"\(\s*\)", " ", line)
    if had_url:
        line = TRAILING_PAGE_COUNT.sub("", line)
    return line


def split_sentences(text: str) -> list[str]:
    """Split after . ! ? before a capital, but not after weekday/month/title abbreviations."""
    parts: list[str] = []
    start = 0
    for match in SENTENCE_END.finditer(text):
        word = match[1].lower()
        if match[2] == "." and (word in ABBREVIATIONS or len(word) == 1):
            continue
        parts.append(text[start : match.start(2) + 1])
        start = match.end()
    parts.append(text[start:])
    return [part.strip() for part in parts if part.strip()]


def clean_lines(text: str) -> list[str]:
    """Physical lines of a page without metadata, with column gutters shown as ` | `."""
    lines: list[str] = []
    for raw in normalize(text).splitlines():
        if is_print_metadata(raw):
            continue
        line = STAMP.sub("", raw, count=1) if STAMP.match(raw) else raw
        line = LEADER_DOTS.sub("   ", strip_markup(line)).strip()
        line = " | ".join(cell for cell in (c.strip() for c in GUTTER.sub(" | ", line).split(" | ")) if cell)
        line = re.sub(r"(?:\s*\|\s*)+", " | ", line).strip(" |")
        if line:
            lines.append(line)
    return lines


def _collapse(text: str) -> str:
    text = re.sub(r"\s+([,;:.)])", r"\1", " ".join(text.split()))
    text = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", text)
    return text.strip(" ;,:-–—|·")


def drop_unbalanced_brackets(text: str) -> str:
    """Remove the torn half of a bracket pair: text up to a stray closer, or from a never-closed opener."""
    opened: list[int] = []
    for index, char in enumerate(text):
        if char in "([":
            opened.append(index)
        elif char in ")]":
            if not opened:
                return drop_unbalanced_brackets(text[index + 1 :])
            opened.pop()
    return text[: opened[0]] if opened else text


def clean_ocr_title(text: str, uncertain: tuple[str, ...] | list[str] = ()) -> str:
    """Drop what OCR got wrong from a title: low-confidence boxes, URL fragments and torn brackets."""
    for box in sorted(uncertain, key=len, reverse=True):
        words = box.split()
        if len(re.findall(r"[A-Za-z]", box)) >= 3:  # one or two letters could be a real word or numeral
            text = re.sub(r"(?<!\w)" + r"\s*".join(map(re.escape, words)) + r"(?!\w)", " ", text, flags=re.IGNORECASE)
    text = URL_FRAGMENT.sub(" ", text)
    return _collapse(drop_unbalanced_brackets(_collapse(text)))


def is_noise_title(title: str) -> bool:
    """True when too little readable text is left: under three letters, or mostly junk tokens."""
    if len(re.findall(r"[A-Za-z]", title)) < 3:
        return True
    tokens = title.split()
    junk = [t for t in tokens if not re.search(r"[A-Za-z0-9]", t) or re.fullmatch(r"[A-Za-z]", t)]
    return len(junk) * 2 > len(tokens)
