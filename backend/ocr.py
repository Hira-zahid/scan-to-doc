"""Thin wrapper around pytesseract for extracting text from images."""

import os

import pytesseract
from PIL import Image

# Allow overriding the tesseract binary location via env var, mainly
# needed on Windows where it isn't auto-added to PATH.
_tesseract_cmd = os.environ.get("TESSERACT_CMD")
if _tesseract_cmd:
    pytesseract.pytesseract.tesseract_cmd = _tesseract_cmd


class OCRError(Exception):
    """Raised when text extraction from an image fails."""


# Treat each image as a single block of text rather than letting Tesseract
# guess the page layout. Tesseract's default auto-segmentation (psm 3) can
# misread justified paragraphs or mixed-size headings as separate columns
# or blocks, which garbles the reading order. Since scans/photos of letters
# and memos are effectively single-column pages, psm 6 avoids that failure
# mode entirely.
_TESSERACT_CONFIG = "--psm 6"


def extract_text(image: Image.Image) -> str:
    """Run OCR on a PIL Image and return the extracted text.

    Preserves line/paragraph breaks as produced by Tesseract's page
    segmentation.
    """
    try:
        text = pytesseract.image_to_string(image, config=_TESSERACT_CONFIG)
    except pytesseract.TesseractNotFoundError as exc:
        raise OCRError(
            "Tesseract OCR engine is not installed or not found on PATH."
        ) from exc
    except Exception as exc:
        raise OCRError(f"OCR failed: {exc}") from exc

    return text.strip()
