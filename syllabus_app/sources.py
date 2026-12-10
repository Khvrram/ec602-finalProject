"""Read local PDF and text sources; OCR pages whose text layer is missing or negligible.

Every failure becomes a ValueError with a message the user can act on, so a bad file
never ends the session. A damaged page is skipped with a note and the rest is offered.
"""

import codecs
from collections.abc import Callable, Sequence
from pathlib import Path
from statistics import median
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from pypdf import PdfReader
from pypdf.errors import DependencyError

from syllabus_app.domain import Page

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".text"}
UNSUPPORTED_HINT = "Choose a PDF or UTF-8 text file (.txt, .md). Export other documents as PDF first."
MAX_TEXT_BYTES = 10 * 1024 * 1024
MAX_OCR_PAGES = 60
SCAN_TEXT_CHARS = 80  # A text layer this short on a mostly-image page is just a footer or stamp.
SCAN_COVERAGE = 0.5
OCR_SCALE, RETRY_SCALE = 2.5, 4.0
LOW_CONFIDENCE = 0.9
GARBLED_SHARE = 0.4
MIN_USEFUL_CHARS = 20
MIN_TEXT_PIXELS = 8  # Rendered rows of ink for a text line; table rules are thinner.


class ReadCancelled(Exception):
    """The student cancelled while a file was being read. Nothing was imported."""


# Called before each page is read: (page number from 1, pages in the file, whether this page needs OCR).
# It may raise ReadCancelled between pages; the reader then stops and releases the file.
ReadProgress = Callable[[int, int, bool], None]


def read_file(path: Path, progress: ReadProgress | None = None) -> list[Page]:
    """Return each page's text and whether it needed OCR. Raises ValueError, or ReadCancelled from `progress`."""
    try:
        if path.suffix.lower() in TEXT_SUFFIXES:
            return read_text_file(path)
        if path.suffix.lower() != ".pdf":
            raise ValueError(UNSUPPORTED_HINT)
        return read_pdf(path, progress)
    except (ValueError, ReadCancelled):
        raise
    except OSError as error:
        raise ValueError(
            f"Could not open {path.name}: {error.strerror or error}. Check the file and its permissions."
        ) from error
    except MemoryError as error:
        raise ValueError(f"{path.name} is too large to read here. Split it or paste the relevant text.") from error
    except Exception as error:
        raise ValueError(
            f"Could not read {path.name} ({type(error).__name__}). "
            "Export a fresh copy, use another file, or paste/add work manually."
        ) from error


def decode_text(data: bytes, name: str) -> str:
    """Decode UTF-8 (with or without BOM) and UTF-16/32; refuse binary and other encodings."""
    if data.startswith(b"%PDF"):
        raise ValueError(f"{name} contains PDF data, not text. Rename it to end in .pdf and import again.")
    if data.startswith(b"PK\x03\x04") or data.startswith(b"\xd0\xcf\x11\xe0"):
        raise ValueError(f"{name} is an office document, not text. Export it as PDF or save it as UTF-8 text.")
    for bom in (codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE, codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        if data.startswith(bom):
            encoding = "utf-32" if len(bom) == 4 else "utf-16"
            return decode_or_explain(data, encoding, name)
    if data.startswith(codecs.BOM_UTF8):
        return decode_or_explain(data, "utf-8-sig", name)
    if b"\x00" in data:
        guessed = guess_utf16(data)
        if guessed is not None:
            return decode_or_explain(data, guessed, name)
        if data.count(b"\x00") > max(3, len(data) // 100):
            raise ValueError(f"{name} looks like binary data, not text. Save it as UTF-8 text or import the PDF.")
    return decode_or_explain(data, "utf-8", name)


def guess_utf16(data: bytes) -> str | None:
    """UTF-16 without a BOM shows as NUL in every other byte of mostly-ASCII text."""
    sample = data[:4096]
    even, odd = sample[0::2].count(0), sample[1::2].count(0)
    half = max(len(sample) // 2, 1)
    if odd > 0.4 * half and even < 0.1 * half:
        return "utf-16-le"
    if even > 0.4 * half and odd < 0.1 * half:
        return "utf-16-be"
    return None


def decode_or_explain(data: bytes, encoding: str, name: str) -> str:
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError as error:
        raise ValueError(
            f"{name} is not UTF-8 text (byte {error.start}). Re-save it as UTF-8, for example "
            "Save As > Encoding > UTF-8 in your editor, then import it again."
        ) from error
    return text.replace("\x00", "")  # A stray NUL would split a word; drop it.


def read_text_file(path: Path) -> list[Page]:
    size = path.stat().st_size
    if size > MAX_TEXT_BYTES:
        raise ValueError(
            f"{path.name} is {size / 1_048_576:.0f} MB; text files are limited to "
            f"{MAX_TEXT_BYTES // 1_048_576} MB. Split it or paste the relevant part."
        )
    text = decode_text(path.read_bytes(), path.name)
    if not text.strip():
        raise ValueError(f"No readable text was found: {path.name} is empty.")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return [Page(part) for part in text.split("\f")]


def open_pdf(path: Path) -> PdfReader:
    data = path.read_bytes()
    if not data:
        raise ValueError(f"{path.name} is empty (0 bytes). Export or download the PDF again.")
    if b"%PDF" not in data[:1024]:
        raise ValueError(f"{path.name} is not a PDF file (no PDF header). Check the file or export it again.")
    try:
        reader = PdfReader(path)
        encrypted = reader.is_encrypted
    except Exception as error:  # pypdf raises many types on damaged files
        raise damaged(path, error) from error
    if encrypted:
        try:
            unlocked = unlock(reader)
        except DependencyError as error:
            raise ValueError(
                f"{path.name} uses encryption this install cannot open. Export an unlocked copy "
                "(print to PDF) and import that."
            ) from error
        if not unlocked:
            raise ValueError(
                f"{path.name} is password-protected. Remove the password or export an unlocked "
                "copy (print to PDF), then import it again."
            )
    return reader


def unlock(reader: PdfReader) -> bool:
    try:
        return bool(reader.decrypt(""))
    except DependencyError:
        raise
    except Exception:
        return False


def damaged(path: Path, error: BaseException) -> ValueError:
    return ValueError(
        f"{path.name} is damaged or truncated ({type(error).__name__}). "
        "Download or export the PDF again, or use a text copy."
    )


def read_pdf(path: Path, progress: ReadProgress | None = None) -> list[Page]:
    reader = open_pdf(path)
    try:
        total = len(reader.pages)
    except Exception as error:
        raise damaged(path, error) from error
    if total == 0:
        raise ValueError(f"{path.name} has no pages. Export the PDF again.")
    layers: list[str | None] = []
    for number in range(total):
        if progress:
            progress(number + 1, total, False)
        layers.append(layer_text(reader, number))
    pages = [Page(text or "") for text in layers]
    candidates = [n for n, text in enumerate(layers) if text is None or len(text.strip()) < SCAN_TEXT_CHARS]
    if not candidates:
        return pages
    try:
        renderer = open_renderer(path)
    except ValueError as error:
        for n in candidates:
            pages[n] = Page(layers[n] or "", notes=(f"Page {n + 1}: {error}",))
        return finish(path, pages)
    try:
        targets = [n for n in candidates if not (layers[n] or "").strip() or looks_scanned(renderer, n)]
        if len(targets) > MAX_OCR_PAGES:
            raise ValueError(
                f"{path.name} needs OCR on {len(targets)} pages; the limit is {MAX_OCR_PAGES}. "
                "Import a text copy or split the file."
            )
        scanner = OcrScanner() if targets else None  # created only when a page needs OCR
        for n in targets:
            if progress:
                progress(n + 1, total, True)
            if scanner is not None:
                pages[n] = ocr_page(renderer, n, layers[n], scanner)
    finally:
        renderer.close()
    return finish(path, pages)


def looks_scanned(renderer: pdfium.PdfDocument, number: int) -> bool:
    """A page with a few characters of text over a big image is a scan with a stamp or footer."""
    try:
        page = renderer[number]
    except Exception:
        return False
    try:
        return image_coverage(page) >= SCAN_COVERAGE
    finally:
        page.close()


def ocr_page(renderer: pdfium.PdfDocument, number: int, layer: str | None, scanner: "OcrScanner") -> Page:
    label = f"Page {number + 1}"
    notes = [f"{label}: the text layer could not be read; OCR was used"] if layer is None else []
    layer = layer or ""
    try:
        page = renderer[number]
    except Exception as error:
        return Page(layer, notes=(*notes, f"{label} could not be opened and was skipped ({type(error).__name__})"))
    try:
        read = scanner.read(page, number + 1)
    except Exception as error:
        return Page(
            layer,
            notes=(*notes, f"{label}: OCR failed and the page was skipped ({type(error).__name__}: {str(error)[:80]})"),
        )
    finally:
        page.close()
    return Page(merge_text(layer, read.text), True, (*notes, *read.notes), read.uncertain)


def finish(path: Path, pages: list[Page]) -> list[Page]:
    if any(page.text.strip() for page in pages):
        return pages
    problems = [note for page in pages for note in page.notes]
    detail = " " + "; ".join(problems[:3]) + "." if problems else ""
    if any(page.ocr for page in pages):
        raise ValueError(
            "No readable text was found after OCR. If the scan is sideways or very faint, "
            "try rotating the file or using a clearer copy, or add work manually." + detail
        )
    raise ValueError(f"No readable text was found in {path.name}. It may be blank or an unsupported scan." + detail)


def layer_text(reader: PdfReader, number: int) -> str | None:
    """Text layer of one page; None when both extraction modes fail (the page is then OCR'd)."""
    try:
        page = reader.pages[number]
    except Exception:
        return None
    for mode in ("layout", "plain"):
        try:
            return page.extract_text(extraction_mode=mode) or ""  # type: ignore[arg-type]
        except Exception:
            continue
    return None


def needs_ocr(text: str) -> str:
    """skip: trust the text layer; ocr: no text; merge: tiny text, OCR only if mostly an image."""
    stripped = text.strip()
    if not stripped:
        return "ocr"
    return "merge" if len(stripped) < SCAN_TEXT_CHARS else "skip"


def open_renderer(path: Path) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(str(path))
    except Exception as error:
        raise ValueError(
            f"{path.name} could not be rendered for OCR ({type(error).__name__}). "
            "Export the PDF again or use a text copy."
        ) from error


def image_coverage(page: pdfium.PdfPage) -> float:
    """Fraction of the page area covered by its largest embedded image."""
    try:
        width, height = page.get_size()
        area = max(width * height, 1.0)
        best = 0.0
        for obj in page.get_objects(filter=[pdfium_raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
            left, bottom, right, top = obj.get_bounds()
            best = max(best, max(right - left, 0) * max(top - bottom, 0) / area)
        return best
    except Exception:
        return 0.0


def merge_text(layer: str, scanned: str) -> str:
    layer = layer.strip()
    if not layer:
        return scanned
    return scanned + "\n" + layer if scanned.strip() else layer


class OcrRead:
    def __init__(self, text: str, notes: Sequence[str] = (), uncertain: Sequence[str] = ()) -> None:
        self.text, self.notes, self.uncertain = text, tuple(notes), tuple(uncertain)


def make_engine() -> Any:
    """Create the local OCR engine on first use; importing it costs about a second."""
    try:
        from rapidocr import RapidOCR

        return RapidOCR(
            params={
                "Global.log_level": "error",
                "EngineConfig.onnxruntime.intra_op_num_threads": 2,
                "EngineConfig.onnxruntime.inter_op_num_threads": 2,
            }
        )
    except Exception as error:
        raise ValueError(
            f"Local OCR is not available ({type(error).__name__}). Use a PDF with a text "
            "layer, paste the text, or add work manually."
        ) from error


class OcrScanner:
    """OCR pages with one engine that is created only when a page needs it."""

    def __init__(self) -> None:
        self.engine = make_engine()

    def read(self, page: pdfium.PdfPage, number: int) -> OcrRead:
        return read_ocr_page(page, self.engine, number)


def read_ocr_page(page: pdfium.PdfPage, engine: Any, number: int = 1) -> OcrRead:
    """Read a page locally; retry sideways scans and low-yield pages; flag uncertain lines."""
    notes: list[str] = []
    first = render(page, OCR_SCALE)
    try:
        if text_bands(first) == 0:
            return OcrRead("")  # A blank page needs no OCR.
        best = scan_image(first, engine)
        if best.weak or best.sideways:
            for angle in (90, 270):
                # Without the 180-degree classifier only the upright reading scores well, which picks the direction.
                turned = first.rotate(angle, expand=True)
                attempt = scan_image(turned, engine, classify=False)
                turned.close()
                if attempt.quality > best.quality:
                    best = attempt
                    notes.append(f"Page {number} looked sideways; OCR read it rotated {angle} degrees")
                if not best.weak and not best.sideways:
                    break
        if best.low_yield():
            for variant in (sharpen(first), render(page, RETRY_SCALE)):
                attempt = scan_image(variant, engine)
                variant.close()
                if attempt.quality > best.quality:
                    best = attempt
                if not best.low_yield():
                    break
    finally:
        first.close()
    if best.weak:
        notes.append(
            f"Page {number}: OCR found little readable text; if this is a scan, "
            "try rotating the file or using a clearer copy"
        )
    elif best.low_yield():
        notes.append(
            f"Page {number}: OCR may have missed text (found {len(best.rows)} of about "
            f"{best.ink_rows} lines); compare with the source"
        )
    if best.garbled:
        notes.append(
            f"Page {number}: OCR text looks garbled ({best.low} of {best.boxes} text boxes "
            "uncertain); check every date against the source"
        )
    elif best.uncertain:
        notes.append(
            f"Page {number}: {len(best.uncertain)} low-confidence OCR line(s); "
            "dates on them are left for you to correct"
        )
    return OcrRead(best.text, notes, best.uncertain)


def sharpen(image: Any) -> Any:
    from PIL import ImageFilter

    return image.filter(ImageFilter.UnsharpMask(radius=4, percent=300, threshold=0))


def text_bands(image: Any) -> int:
    """Count bands of ink tall enough to be text (rules and borders are thinner), even if faint."""
    import numpy as np

    gray = np.asarray(image.convert("L")).astype(np.int16)
    inked = (gray < np.median(gray) - 12).sum(axis=1) > max(2, gray.shape[1] * 0.002)
    bands, run = 0, 0
    for row in [*inked, False]:
        if row:
            run += 1
            continue
        bands += run >= MIN_TEXT_PIXELS
        run = 0
    return bands


def render(page: pdfium.PdfPage, scale: float, rotation: int = 0) -> Any:
    bitmap = page.render(scale=scale)
    try:
        image = bitmap.to_pil().convert("RGB")
    finally:
        bitmap.close()
    return image.rotate(rotation, expand=True) if rotation else image


Block = tuple[float, float, float, float, str, float]  # center y, left, right, height, text, score


class Scan:
    """One OCR pass: rows of text boxes laid out so table columns stay visible."""

    def __init__(self, blocks: list[Block], ink_rows: int = 0) -> None:
        self.blocks, self.ink_rows = blocks, ink_rows
        self.boxes = len(blocks)
        self.chars = sum(len(block[4].strip()) for block in blocks)
        confident = sum(len(block[4].strip()) for block in blocks if block[5] >= LOW_CONFIDENCE)
        self.score = confident + (self.chars - confident) * 0.3
        self.low = sum(1 for block in blocks if block[5] < LOW_CONFIDENCE)
        tiny = sum(1 for block in blocks if len(block[4].strip()) <= 2 or block[5] < 0.6)
        self.garbled = self.boxes >= 5 and tiny / self.boxes >= GARBLED_SHARE
        self.weak = self.chars < MIN_USEFUL_CHARS
        tall = sum(1 for block in blocks if len(block[4].strip()) >= 3 and block[3] > 1.2 * (block[2] - block[1]))
        self.sideways = self.boxes >= 2 and tall > 0.6 * self.boxes
        self.quality = self.score * (0.5 if self.sideways else 1.0)
        rows = group_rows(blocks)
        self.rows = rows
        self.text = layout(rows)
        self.uncertain = tuple(
            " ".join(block[4].split()) for block in blocks if block[5] < LOW_CONFIDENCE and block[4].strip()
        )

    def low_yield(self) -> bool:
        """Too little text, too uncertain, or far fewer text rows than the page has bands of ink."""
        return (
            self.weak
            or self.garbled
            or self.low >= 0.3 * self.boxes
            or (self.ink_rows >= 3 and len(self.rows) < 0.6 * self.ink_rows)
        )


def scan_image(image: Any, engine: Any, classify: bool = True) -> Scan:
    import numpy as np

    result = engine(np.asarray(image), use_cls=classify)
    scan = scan_result(result)
    scan.ink_rows = text_bands(image)
    return scan


def scan_result(result: Any) -> Scan:
    texts = getattr(result, "txts", None)
    boxes = getattr(result, "boxes", None)
    if texts is None:
        return Scan([])
    scores = getattr(result, "scores", None)
    scores = (1.0,) * len(texts) if scores is None else scores
    if boxes is None:
        return Scan(
            [(10.0 * i, 0.0, 10.0, 10.0, text, float(score)) for i, (text, score) in enumerate(zip(texts, scores))]
        )
    blocks: list[Block] = []
    for box, text, score in zip(boxes, texts, scores):
        top, bottom = (float(f(point[1] for point in box)) for f in (min, max))
        left, right = (float(f(point[0] for point in box)) for f in (min, max))
        blocks.append(((top + bottom) / 2, left, right, bottom - top, str(text), float(score)))
    return Scan(blocks)


def group_rows(blocks: list[Block]) -> list[list[Block]]:
    """OCR sees a table's date and topic as separate boxes; group by height, then read left to right."""
    if not blocks:
        return []
    tolerance = median(block[3] for block in blocks) * 0.45
    rows: list[list[Block]] = []
    for block in sorted(blocks, key=lambda b: (b[0], b[1])):
        if rows and abs(block[0] - rows[-1][0][0]) <= tolerance:
            rows[-1].append(block)
        else:
            rows.append([block])
    return [sorted(row, key=lambda b: b[1]) for row in rows]


def layout(rows: list[list[Block]]) -> str:
    """One line per row: the first box indented by its page position, later boxes two spaces apart.

    Wider gaps would read as table gutters; keeping two spaces still lets cells be told apart.
    """
    blocks = [block for row in rows for block in row if block[4].strip()]
    if not blocks:
        return ""
    char_width = max(median((b[2] - b[1]) / len(b[4]) for b in blocks), 1.0)
    origin = min(block[1] for block in blocks)
    edges = sorted({block[1] for block in blocks})
    snapped: dict[float, float] = {}
    anchor = None
    for edge in edges:  # Left edges within a few characters of each other share one indent.
        if anchor is None or edge - anchor > 4 * char_width:
            anchor = edge
        snapped[edge] = anchor
    lines = []
    for row in rows:
        cells = [block for block in row if block[4].strip()]
        if cells:
            indent = int((snapped[cells[0][1]] - origin) / char_width)
            lines.append(" " * indent + "  ".join(block[4].strip() for block in cells))
        else:
            lines.append("")
    return chr(10).join(lines)
