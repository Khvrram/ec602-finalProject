"""Keep the documentation's relative links, anchors and delivery wording honest."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SKIPPED = {".venv", ".setup-venv", ".trial-venv", ".claude", "output", "tmp", "local-inputs", "node_modules"}


def documents() -> list[Path]:
    return [path for path in ROOT.rglob("*.md") if not SKIPPED & set(path.relative_to(ROOT).parts)]


def slug(heading: str) -> str:
    text = re.sub(r"<[^>]+>", "", re.sub(r"[`*_]", "", heading.strip().lower()))
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text))


def anchors(path: Path) -> set[str]:
    found: set[str] = set()
    counts: dict[str, int] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"#{1,6}\s+(.*)", line)
        if match:
            base = slug(match.group(1))
            found.add(base if base not in counts else f"{base}-{counts[base]}")
            counts[base] = counts.get(base, 0) + 1
    return found


def test_relative_links_and_anchors_resolve() -> None:
    problems = []
    for document in documents():
        for link in re.findall(r"\]\(([^)\s]+)\)", document.read_text(encoding="utf-8")):
            if link.startswith(("http://", "https://", "mailto:")):
                continue
            name, _, fragment = link.partition("#")
            target = (document.parent / name).resolve() if name else document
            if not target.exists():
                problems.append(f"{document.relative_to(ROOT)}: missing {link}")
            elif fragment and target.suffix == ".md" and fragment not in anchors(target):
                problems.append(f"{document.relative_to(ROOT)}: no heading for {link}")
    assert not problems, "\n".join(problems)


def test_report_has_no_author_instructions_or_unreproducible_claims() -> None:
    report = (ROOT / "REPORT.md").read_text(encoding="utf-8")
    for phrase in ("Replace this report", "pending recording", "Working report", "Independently reviewed"):
        assert phrase not in report
    assert "cannot be regenerated from" in report  # Local-run numbers are labelled as such.


def test_delivery_record_names_the_demonstrated_commit_video_and_open_issues() -> None:
    delivery = (ROOT / "docs/delivery.md").read_text(encoding="utf-8")
    assert "issues/49" in delivery and "issues/107" in delivery and "issues/168" in delivery
    assert "da036a3ab00cef0bc86d09f6155c89e1932b0937" in delivery and "youtu.be/" in delivery
