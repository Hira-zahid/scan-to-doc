"""Flask server exposing the scan-to-doc API.

Core endpoint: POST /api/convert
  - multipart/form-data, one or more files under the "images" field
  - runs preprocess -> OCR on each image in upload order
  - combines the text into one .docx (page break between images)
  - returns JSON with the extracted text (so a client can show a
    preview) plus the generated .docx, base64-encoded, ready to save

This module only wires HTTP concerns together. OCR, preprocessing and
doc generation live in their own modules (ocr.py, preprocess.py,
docgen.py) so a future mobile app backend can reuse them unchanged.
"""

import base64
import os
import shutil
import uuid

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from PIL import Image, UnidentifiedImageError

from docgen import build_docx
from ocr import OCRError, extract_text
from preprocess import preprocess_image
from translate import (
    RTL_LANGUAGES,
    SUPPORTED_LANGUAGES,
    TranslationError,
    translate_text,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
OUTPUT_FOLDER = os.path.join(BASE_DIR, "output")
FRONTEND_FOLDER = os.path.join(os.path.dirname(BASE_DIR), "frontend")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "tif", "tiff", "bmp", "gif", "webp"}
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50 MB per request

app = Flask(__name__, static_folder=None)
CORS(app)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)


def _allowed_file(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_EXTENSIONS


def _translate_pages(page_texts, target_lang):
    """Translate each page, raising TranslationError with a user-facing message."""
    try:
        return [translate_text(text, target_lang) for text in page_texts]
    except TranslationError as exc:
        raise TranslationError(
            f"Translation to {SUPPORTED_LANGUAGES[target_lang]} failed: {exc}"
        ) from exc


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/api/languages", methods=["GET"])
def languages():
    return jsonify(
        {
            "languages": [
                {"code": code, "name": name}
                for code, name in SUPPORTED_LANGUAGES.items()
            ]
        }
    )


@app.route("/api/convert", methods=["POST"])
def convert():
    files = request.files.getlist("images")
    files = [f for f in files if f and f.filename]

    if not files:
        return jsonify({"error": "No images were uploaded."}), 400

    target_lang = (request.form.get("target_lang") or "").strip()
    if target_lang and target_lang not in SUPPORTED_LANGUAGES:
        return jsonify({"error": f"'{target_lang}' isn't a supported language."}), 400

    for f in files:
        if not _allowed_file(f.filename):
            return (
                jsonify(
                    {
                        "error": (
                            f"'{f.filename}' isn't a supported image type. "
                            "Please upload JPG, PNG, TIFF, BMP, GIF or WEBP files."
                        )
                    }
                ),
                400,
            )

    job_id = uuid.uuid4().hex
    job_upload_dir = os.path.join(UPLOAD_FOLDER, job_id)
    os.makedirs(job_upload_dir, exist_ok=True)

    try:
        page_texts = []

        for index, f in enumerate(files):
            saved_path = os.path.join(job_upload_dir, f"{index:03d}_{f.filename}")
            f.save(saved_path)

            try:
                with Image.open(saved_path) as img:
                    img.load()
                    img = img.convert("RGB")
            except UnidentifiedImageError:
                return (
                    jsonify(
                        {
                            "error": (
                                f"'{f.filename}' could not be read as an image. "
                                "Please make sure it's a valid photo or scan."
                            )
                        }
                    ),
                    400,
                )

            processed_img = preprocess_image(img)

            try:
                text = extract_text(processed_img)
            except OCRError as exc:
                return (
                    jsonify(
                        {
                            "error": (
                                "Text extraction failed for "
                                f"'{f.filename}': {exc}"
                            )
                        }
                    ),
                    500,
                )

            page_texts.append(text)

        original_page_texts = list(page_texts)

        if target_lang:
            try:
                page_texts = _translate_pages(page_texts, target_lang)
            except TranslationError as exc:
                return jsonify({"error": str(exc)}), 502

        is_rtl = target_lang in RTL_LANGUAGES
        docx_stream = build_docx(page_texts, rtl=is_rtl)

    finally:
        shutil.rmtree(job_upload_dir, ignore_errors=True)

    output_filename = f"scan-to-doc-{job_id}.docx"
    docx_base64 = base64.b64encode(docx_stream.read()).decode("ascii")

    return jsonify(
        {
            "pages": page_texts,
            "original_pages": original_page_texts,
            "filename": output_filename,
            "docx_base64": docx_base64,
            "is_rtl": is_rtl,
        }
    )


@app.route("/api/translate", methods=["POST"])
def translate_endpoint():
    """Re-translate already-extracted text without re-uploading images.

    Lets a client retry a translation (the free translation service is
    occasionally inconsistent) in a couple of seconds, instead of
    re-running OCR from scratch.
    """
    data = request.get_json(silent=True) or {}
    pages = data.get("pages")
    target_lang = (data.get("target_lang") or "").strip()

    if not isinstance(pages, list) or not pages or not all(
        isinstance(p, str) for p in pages
    ):
        return (
            jsonify({"error": "Request must include a non-empty 'pages' list of text."}),
            400,
        )

    if not target_lang or target_lang not in SUPPORTED_LANGUAGES:
        return jsonify({"error": f"'{target_lang}' isn't a supported language."}), 400

    try:
        translated_pages = _translate_pages(pages, target_lang)
    except TranslationError as exc:
        return jsonify({"error": str(exc)}), 502

    is_rtl = target_lang in RTL_LANGUAGES
    docx_stream = build_docx(translated_pages, rtl=is_rtl)
    docx_base64 = base64.b64encode(docx_stream.read()).decode("ascii")

    return jsonify(
        {
            "pages": translated_pages,
            "original_pages": pages,
            "filename": f"scan-to-doc-{uuid.uuid4().hex}.docx",
            "docx_base64": docx_base64,
            "is_rtl": is_rtl,
        }
    )


@app.errorhandler(413)
def too_large(_error):
    return (
        jsonify({"error": "Upload is too large. Please use smaller images or fewer files."}),
        413,
    )


# --- Serve the plain HTML/JS/CSS frontend from the same server ---

@app.route("/")
def serve_index():
    return send_from_directory(FRONTEND_FOLDER, "index.html")


@app.route("/<path:filename>")
def serve_frontend_asset(filename):
    return send_from_directory(FRONTEND_FOLDER, filename)


if __name__ == "__main__":
    from tesseract_setup import ensure_tesseract_installed

    ensure_tesseract_installed()
    app.run(host="0.0.0.0", port=5000, debug=True)
