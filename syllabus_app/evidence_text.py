"""One plain sentence of evidence per proposal, for review screens in both interfaces (#111).

The stored context can be a whole paragraph or several deadlines on one line. The review screen shows only
the clause that holds this item's title and date; the full text stays under "details".
"""

import re

from syllabus_app.dates import find_dates
from syllabus_app.domain import Evidence

LIMIT = 150
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")
TRAILING_TIME = re.compile(r"[,\s]*(?:at|@|from|by|before)?\s*\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m\.?)?"
                           r"(?:\s*[-–]\s*\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m\.?)?)?", re.IGNORECASE)
STOPWORDS = {"the", "and", "due", "for", "exam", "date"}


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{2,}", text.casefold()) if w not in STOPWORDS} or set(
        re.findall(r"[a-z0-9]{2,}", text.casefold()))


def clauses(sentence: str) -> list[str]:
    """Split a sentence that lists several dated items into one clause per date."""
    dates = find_dates(sentence)
    if len(dates) < 2:
        return [sentence]
    cuts: list[int] = []
    if dates[0].start < 3:  # "Oct 20 Midterm; Dec 15 Final": each date starts its clause
        cuts = [d.start for d in dates[1:]]
    else:  # "Midterm October 20 at 5pm Final December 15": each date (and its time) ends its clause
        for mention in dates[:-1]:
            tail = TRAILING_TIME.match(sentence, mention.end)
            cuts.append(tail.end() if tail else mention.end)
    pieces, previous = [], 0
    for cut in [*cuts, len(sentence)]:
        pieces.append(sentence[previous:cut].strip(" ,;:-"))
        previous = cut
    return [piece for piece in pieces if piece]


def evidence_sentence(context: str, title: str) -> str:
    """The clause of `context` that best matches `title`, shortened to one readable line."""
    text = " ".join(context.split())
    if not text:
        return ""
    wanted = words(title)
    options = [clause for sentence in SENTENCE_END.split(text) for clause in clauses(sentence)] or [text]
    best = max(options, key=lambda option: (len(wanted & words(option)), bool(find_dates(option))))
    return best if len(best) <= LIMIT else best[:LIMIT - 1].rstrip() + "…"


def evidence_line(evidence: Evidence, title: str, source_name: str = "") -> str:
    """For example: Found "Homework 4 due Oct 7" on page 2 of syllabus.pdf (read by OCR)."""
    if evidence.page is None:
        return "Typed in by you; no source file."
    sentence = evidence_sentence(evidence.context, title) or "(no text)"
    if source_name == "Pasted announcement":
        where = "the pasted text" if evidence.page == 1 else f"page {evidence.page} of the pasted text"
    else:
        where = f"page {evidence.page}" + (f" of {source_name}" if source_name else "")
    preposition = "in" if where.startswith("the pasted") else "on"
    return f'Found "{sentence}" {preposition} {where}' + (" (read by OCR)." if evidence.ocr else ".")
