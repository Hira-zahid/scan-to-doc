"""Image preprocessing step, run before OCR.

Auto-rotates the image upright (using Tesseract's orientation
detection), upscales low-resolution images, and boosts contrast to
help OCR accuracy. Orientation detection is best-effort: if it fails
(e.g. too little text on the page), the image is used as-is rather
than failing the request.
"""

import os
import re

import pytesseract
from PIL import Image, ImageOps

_tesseract_cmd = os.environ.get("TESSERACT_CMD")
if _tesseract_cmd:
    pytesseract.pytesseract.tesseract_cmd = _tesseract_cmd


def preprocess_image(image: Image.Image) -> Image.Image:
    """Take a PIL Image and return a preprocessed PIL Image, ready for OCR."""
    image = _auto_rotate(image)
    image = _upscale_if_small(image)
    image = _enhance_contrast(image)
    return image


def _auto_rotate(image: Image.Image) -> Image.Image:
    """Rotate the image upright based on Tesseract's orientation detection."""
    try:
        osd = pytesseract.image_to_osd(image)
        match = re.search(r"Rotate: (\d+)", osd)
        angle = int(match.group(1)) if match else 0
    except Exception:
        return image

    if angle == 0:
        return image
    return image.rotate(-angle, expand=True, fillcolor="white")


def _upscale_if_small(image: Image.Image, min_long_side: int = 1800) -> Image.Image:
    """Scale up low-resolution images (e.g. compressed screenshots) so small
    text has enough pixels for Tesseract to read reliably.
    """
    width, height = image.size
    long_side = max(width, height)
    if long_side >= min_long_side:
        return image

    scale = min(min_long_side / long_side, 3.0)
    new_size = (round(width * scale), round(height * scale))
    return image.resize(new_size, Image.LANCZOS)


def _enhance_contrast(image: Image.Image) -> Image.Image:
    """Grayscale + stretch contrast so faint scans have more OCR-usable signal."""
    grayscale = ImageOps.grayscale(image)
    return ImageOps.autocontrast(grayscale, cutoff=1)
