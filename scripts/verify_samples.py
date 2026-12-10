"""Verify local acceptance file identities and per-page text/OCR routes."""

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MANIFEST = Path(__file__).resolve().parents[1] / "tests/fixtures/reference_sources.json"


@dataclass(frozen=True)
class ExpectedSource:
    filename: str
    sha256: str
    page_routes: tuple[str, ...]


def inspect_source(path: Path, expected: ExpectedSource) -> list[str]:
    """Return mismatches without modifying or dumping the source document."""
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected.sha256:
        return ["SHA-256 differs; re-label this version before accepting it"]
    reader = PdfReader(path)
    routes = tuple("text" if (p.extract_text() or "").strip() else "ocr" for p in reader.pages)
    if routes != expected.page_routes:
        return [f"Expected page routes {expected.page_routes}, found {routes}"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+", help="All three supplied PDF paths")
    args = parser.parse_args()
    records = json.loads(MANIFEST.read_text(encoding="utf-8"))["sources"]
    expected = {
        r["filename"]: ExpectedSource(r["filename"], r["sha256"], tuple(r["page_routes"]))
        for r in records
    }
    names = [path.name for path in args.files]
    if len(names) != len(set(names)) or set(names) != set(expected):
        parser.error("Supply each registered file exactly once: " + ", ".join(expected))
    failed = False
    for path in args.files:
        try:
            errors = inspect_source(path, expected[path.name])
        except (OSError, ValueError, PdfReadError) as error:
            errors = [str(error)]
        if errors:
            failed = True
            print(f"FAIL {path.name}: " + "; ".join(errors))
        else:
            print(f"PASS {path.name}: identity and page routes match")
    print("Source identities and text/OCR routes checked. Run verify_local_workflow.py to check extracted work.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
