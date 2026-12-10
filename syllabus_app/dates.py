"""Parse explicit syllabus dates without guessing ambiguous values."""

import re
from datetime import datetime

MONTHS = "January February March April May June July August September October November December".split()
MONTH_NAMES = "|".join(MONTHS + [month[:3] for month in MONTHS] + ["Sept"])
DAY = r"\d{1,2}(?:st|nd|rd|th)?"
# Avoid reading an exam time such as "11 pm" as a two-digit year.
YEAR = r"(?:,?\s+(?:\d{4}|\d{2})(?![\d:]|\s*[ap]\.?m\b))?"
DATE_PATTERN = re.compile(
    rf"\b(?:\d{{4}}-\d{{1,2}}-\d{{1,2}}|"
    rf"(?:{MONTH_NAMES})\.?\s+{DAY}{YEAR}|"
    rf"{DAY}\s+(?:{MONTH_NAMES})\.?{YEAR}|"
    r"\d{1,2}/\d{1,2}(?:/(?:\d{4}|\d{2}))?)(?![\w/])",
    re.IGNORECASE,
)


def parse_date(text: str, year: int | None) -> tuple[str | None, str]:
    """Return an ISO date, or a short explanation of why it needs review."""
    if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", text):
        formats = ["%Y-%m-%d"]
    else:
        text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text, flags=re.IGNORECASE)
        text = re.sub(r"\bSept\b", "Sep", text, flags=re.IGNORECASE)
        text = " ".join(text.replace(",", " ").replace(".", "").split())
        parts = text.split("/") if "/" in text else text.split()
        if len(parts) == 2:
            if year is None:
                return None, "Missing year"
            text += ("/" if "/" in text else " ") + str(year)
        elif len(parts[-1]) != 4:
            return None, "Use a four-digit year"
        formats = ["%m/%d/%Y", "%d/%m/%Y"] if "/" in text else [
            "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y",
        ]
    possible = set()
    for date_format in formats:
        try:
            possible.add(datetime.strptime(text, date_format).date().isoformat())
        except ValueError:
            continue
    if len(possible) == 1:
        return possible.pop(), ""
    if len(possible) > 1:
        return None, "Ambiguous month/day order"
    return None, "Invalid date"
