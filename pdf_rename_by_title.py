#!/usr/bin/env python3
"""
Rename PDFs in a folder using the first heading.
New name = immediate folder name + first significant word from heading (e.g., Reports_Python.pdf).
"""

import argparse
import re
import sys
from pathlib import Path
from typing import List, Union, Any

try:
    from pypdf import PdfReader
except ImportError:
    print("Install pypdf: pip install pypdf", file=sys.stderr)
    sys.exit(1)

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


def _first_heading_from_text(reader: PdfReader) -> str | None:
    """Use first non-empty line of text on the first page as heading."""
    if not reader.pages:
        return None
    text = reader.pages[0].extract_text()
    if not text:
        return None
    for line in text.splitlines():
        line = line.strip()
        if line and len(line) < 500:  # skip noise/boilerplate
            return line
    return None


def get_pdf_first_heading(pdf_path: Path) -> str | None:
    """
    Get the first heading only: outline/bookmark or first line of text on page 1.
    Does not use metadata title.
    """
    try:
        reader = PdfReader(pdf_path)
        heading = _first_heading_from_outline(reader)
        if heading:
            return heading
        heading = _first_heading_from_text(reader)
        if heading:
            return heading
    except Exception:
        pass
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
