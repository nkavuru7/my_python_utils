#!/usr/bin/env python3
"""
Rename PDFs in a folder using the first heading.
Supports digital PDFs (bold line, outline, plain text) and scanned PDFs (OCR).
New name = immediate folder name + first significant word from heading (e.g., Reports_Python.pdf).
"""

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, List, Union

try:
    from pypdf import PdfReader
except ImportError:
    print("Install pypdf: pip install pypdf", file=sys.stderr)
    sys.exit(1)

# Optional: for scanned PDFs (OCR). Install: pip install pymupdf pytesseract Pillow
# Tesseract OCR must be installed on the system: https://github.com/tesseract-ocr/tesseract
_OCR_AVAILABLE = False
try:
    import fitz  # PyMuPDF
    from PIL import Image
    import pytesseract
    _OCR_AVAILABLE = True
except ImportError:
    pass

# Words to skip when picking "the name" (use first word that isn't one of these)
STOPWORDS = frozenset({"a", "an", "the", "of", "in", "on", "to", "for", "and", "or"})


def _first_heading_from_outline(reader: PdfReader) -> str | None:
    """Extract the first top-level outline/bookmark title (first heading)."""
    outline = getattr(reader, "outline", None)
    if not outline:
        return None

    def first_title(items: List[Union[Any, List[Any]]]) -> str | None:
        for item in items:
            if isinstance(item, list):
                # Recurse into nested; we want the very first heading
                t = first_title(item)
                if t:
                    return t
            else:
                title = getattr(item, "title", None)
                if title and str(title).strip():
                    return str(title).strip()
        return None

    return first_title(outline)


def _is_bold_font(font_dictionary: Any) -> bool:
    """True if font_dictionary indicates a bold font (e.g. BaseFont contains 'Bold')."""
    if not font_dictionary:
        return False
    base_font = font_dictionary.get("/BaseFont")
    if base_font is None:
        return False
    return "bold" in str(base_font).lower()


def _first_bold_line_from_page(reader: PdfReader) -> str | None:
    """Extract the first line of the first page that is rendered in BOLD."""
    if not reader.pages:
        return None

    # Collect (text, is_bold, y) for each fragment via visitor
    fragments: list[tuple[str, bool, float]] = []

    def visitor(text: str, cm: Any, tm: Any, font_dict: Any, font_size: float) -> None:
        if text:
            y = float(tm[5]) if tm and len(tm) >= 6 else 0.0
            fragments.append((text, _is_bold_font(font_dict), y))

    try:
        reader.pages[0].extract_text(visitor_text=visitor)
    except Exception:
        return None

    if not fragments:
        return None

    # Group fragments by line (same y, with small tolerance)
    LINE_Y_TOLERANCE = 2.0

    def y_key(y: float) -> float:
        return round(y / LINE_Y_TOLERANCE) * LINE_Y_TOLERANCE

    lines: dict[float, list[tuple[str, bool]]] = defaultdict(list)
    for text, is_bold, y in fragments:
        lines[y_key(y)].append((text, is_bold))

    # Sort by y descending (PDF y often decreases down the page)
    for y in sorted(lines.keys(), reverse=True):
        parts = lines[y]
        line_text = "".join(t for t, _ in parts).strip()
        if not line_text or len(line_text) > 500:
            continue
        if any(is_bold for _, is_bold in parts):
            return line_text

    return None


def _first_plain_line_from_page(reader: PdfReader) -> str | None:
    """First non-empty line on first page (fallback when no bold line)."""
    if not reader.pages:
        return None
    text = reader.pages[0].extract_text()
    if not text:
        return None
    for line in text.splitlines():
        line = line.strip()
        if line and len(line) < 500:
            return line
    return None


def _first_heading_from_ocr(pdf_path: Path) -> str | None:
    """
    For scanned PDFs: render first page to image and run OCR (Tesseract).
    Uses layout data to return the *first heading* = top-most substantial line on the page.
    Requires: pymupdf, pytesseract, Pillow; Tesseract OCR installed on system.
    """
    if not _OCR_AVAILABLE:
        return None
    try:
        doc = fitz.open(pdf_path)
        if doc.page_count == 0:
            doc.close()
            return None
        page = doc[0]
        # 2x zoom (~144 dpi) for better OCR on typical scans
        mat = fitz.Matrix(2.0, 2.0)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        doc.close()
        # PyMuPDF pixmap: samples are RGB bytes
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

        # Use layout data to get first line by position (top of page = first heading)
        try:
            from pytesseract import Output
            data = pytesseract.image_to_data(img, output_type=Output.DICT)
        except Exception:
            data = None

        if data and data.get("text"):
            # Group words by line_num; Tesseract assigns same line_num to words on same line
            n = len(data["text"])
            line_words: dict[int, list[tuple[int, str]]] = defaultdict(list)
            for i in range(n):
                text = (data["text"][i] or "").strip()
                if not text:
                    continue
                conf = int(data["conf"][i]) if i < len(data["conf"]) else 0
                if conf >= 0 and conf < 30:  # skip very low confidence
                    continue
                top = int(data["top"][i]) if i < len(data["top"]) else 0
                line_num = int(data["line_num"][i]) if i < len(data["line_num"]) else 0
                line_words[line_num].append((top, text))
            if line_words:
                # Sort lines by top (top of page = first heading)
                for line_num in sorted(line_words.keys(), key=lambda ln: min(t for t, _ in line_words[ln])):
                    words = [w for _, w in sorted(line_words[line_num], key=lambda x: x[0])]
                    line_text = " ".join(words).strip()
                    if line_text and len(line_text) < 500:
                        return line_text
        # Fallback: plain image_to_string, first non-empty line
        text = pytesseract.image_to_string(img)
        for line in text.splitlines():
            line = line.strip()
            if line and len(line) < 500:
                return line
    except Exception:
        pass
    return None


def get_pdf_first_heading(pdf_path: Path) -> str | None:
    """
    Get the first heading: digital PDF (bold line, outline, plain line) then OCR for scanned PDFs.
    Does not use metadata title.
    """
    try:
        reader = PdfReader(pdf_path)
        heading = _first_bold_line_from_page(reader)
        if heading:
            return heading
        heading = _first_heading_from_outline(reader)
        if heading:
            return heading
        heading = _first_plain_line_from_page(reader)
        if heading:
            return heading
    except Exception:
        pass
    # Scanned PDFs: use OCR on first page
    heading = _first_heading_from_ocr(pdf_path)
    if heading:
        return heading
    return None


def first_name_from_heading(heading: str) -> str:
    """Pick first significant word from heading for the filename 'name' part."""
    words = re.findall(r"[A-Za-z0-9]+", heading)
    for w in words:
        if w and w.lower() not in STOPWORDS:
            return sanitize_filename_part(w)
    return sanitize_filename_part(words[0]) if words else "document"


def sanitize_filename_part(s: str) -> str:
    """Make a string safe for use in a filename (one segment)."""
    s = re.sub(r'[<>:"/\\|?*\s]+', "_", s)
    return s.strip("_") or "document"


def build_new_basename(folder: Path, heading: str) -> str:
    """Build new filename stem: FolderName_FirstName (e.g., Reports_Python)."""
    folder_name = sanitize_filename_part(folder.name) or "folder"
    name = first_name_from_heading(heading)
    return f"{folder_name}_{name}"


def rename_pdfs_in_folder(
    folder: Path,
    dry_run: bool = True,
    overwrite: bool = False,
) -> None:
    """Find all PDFs in folder, derive new name from folder name + first heading, optionally rename."""
    folder = folder.resolve()
    if not folder.is_dir():
        print(f"Not a directory: {folder}", file=sys.stderr)
        return

    pdfs = sorted(folder.glob("*.pdf"))
    if not pdfs:
        print(f"No PDF files in {folder}")
        return

    mode = " (dry run)" if dry_run else ""
    print(f"Folder: {folder}{mode}\n")

    for pdf_path in pdfs:
        heading = get_pdf_first_heading(pdf_path)

        if not heading:
            print(f"  Skip (no first heading): {pdf_path.name}")
            continue

        new_stem = build_new_basename(folder, heading)
        new_path = pdf_path.parent / f"{new_stem}.pdf"

        if new_path == pdf_path:
            print(f"  Unchanged: {pdf_path.name}")
            continue

        if new_path.exists() and not overwrite:
            print(f"  Skip (exists): {pdf_path.name} -> {new_path.name}")
            continue

        print(f"  {pdf_path.name} -> {new_path.name}")
        if not dry_run:
            pdf_path.rename(new_path)

    if dry_run:
        print("\nRun with --execute to apply renames.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Rename PDFs by first heading: new name = folder name + first word (e.g., Reports_Python.pdf)."
    )
    parser.add_argument(
        "folder",
        type=Path,
        nargs="?",
        default=Path.cwd(),
        help="Folder containing PDFs (default: current directory)",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually rename files (default is dry run)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite if target filename already exists",
    )
    args = parser.parse_args()

    rename_pdfs_in_folder(
        args.folder,
        dry_run=not args.execute,
        overwrite=args.overwrite,
    )


if __name__ == "__main__":
    main()
