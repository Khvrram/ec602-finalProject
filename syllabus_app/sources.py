"""Read local PDF and text sources, using OCR only for pages without text."""

from pathlib import Path
from statistics import median

import pypdfium2 as pdfium
from pypdf import PdfReader
from rapidocr import RapidOCR
from rapidocr.utils.output import RapidOCROutput

from syllabus_app.domain import Page


def read_file(path: Path) -> list[Page]:
    """Return each page's text and whether it needed OCR."""
    if path.suffix.lower() in {".txt", ".md"}:
        return [
            Page(text)
            for text in path.read_text(encoding="utf-8-sig").split("\f")
        ]
    if path.suffix.lower() != ".pdf":
        raise ValueError("Choose a PDF or UTF-8 text file.")

    pages: list[Page] = []
    renderer = None
    engine = None
    try:
        for number, page in enumerate(PdfReader(path).pages):
            text = page.extract_text(extraction_mode="layout") or ""
            used_ocr = not text.strip()
            if used_ocr:
                if renderer is None:
                    renderer = pdfium.PdfDocument(str(path))
                    engine = RapidOCR(params={
                        "Global.log_level": "error",
                        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
                        "EngineConfig.onnxruntime.inter_op_num_threads": 2,
                    })
                assert engine is not None
                text = read_ocr_page(renderer[number], engine)
            pages.append(Page(text, used_ocr))
    finally:
        if renderer is not None:
            renderer.close()
    if not any(page.text.strip() for page in pages):
        raise ValueError("No readable text was found.")
    return pages


def read_ocr_page(page: pdfium.PdfPage, engine: RapidOCR) -> str:
    """Read a page locally and keep table cells on the same text row."""
    bitmap = page.render(scale=2.5)
    image = bitmap.to_pil()
    try:
        result = engine(image)
    finally:
        image.close()
        bitmap.close()
        page.close()
    if not isinstance(result, RapidOCROutput) or result.txts is None:
        return ""
    if result.boxes is None:
        return "\n".join(result.txts)

    # OCR sees a table's date and topic as separate boxes. Group by height,
    # then read each row from left to right to keep useful context.
    blocks = []
    for box, text in zip(result.boxes, result.txts):
        top = float(min(point[1] for point in box))
        bottom = float(max(point[1] for point in box))
        left = float(min(point[0] for point in box))
        blocks.append(((top + bottom) / 2, left, bottom - top, text))
    if not blocks:
        return ""
    tolerance = median(block[2] for block in blocks) * 0.45
    rows = []
    for block in sorted(blocks):
        if rows and abs(block[0] - rows[-1][0][0]) <= tolerance:
            rows[-1].append(block)
        else:
            rows.append([block])
    return "\n".join(
        "  ".join(block[3] for block in sorted(row, key=lambda block: block[1]))
        for row in rows
    )
