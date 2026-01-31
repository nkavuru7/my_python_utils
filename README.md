# my_python_utils
Repository will host a bunch of python utilities that can be reused.

## pdf_rename_by_title.py
Rename PDFs in a folder using the first heading. New name = folder name + first word (e.g. `Reports_Python.pdf`).

- **Digital PDFs:** uses first bold line, outline/bookmark, or first plain line.
- **Scanned PDFs:** uses OCR (Tesseract) on the first page when embedded text is missing.

**Install (required):** `pip install pypdf`

**For scanned PDFs (optional):**
1. Install Tesseract OCR: [tesseract-ocr/tesseract](https://github.com/tesseract-ocr/tesseract) (Windows: add to PATH).
2. `pip install pymupdf pytesseract Pillow`

**Usage:** `python pdf_rename_by_title.py [folder]` (dry run). Use `--execute` to rename.
