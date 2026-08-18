# Scan to Doc

Turn photos of scanned documents into an editable Word (.docx) file.
OCR and document generation run entirely on your own machine — no
cloud services, no external API calls, your images never leave the
device. An optional translation step (e.g. English → Urdu) sends only
the *extracted text* to a free online translation service — never the
images — and can be skipped entirely by leaving the language picker on
"Original text".

- **Backend:** Flask API (Python) using `pytesseract` for OCR,
  `python-docx` for generating the Word file, and `deep-translator`
  for optional text translation.
- **Frontend:** plain HTML/CSS/JS, mobile-friendly, served by the same
  Flask app.

The backend is a clean, stateless HTTP API (`POST /api/convert`), so
it can be reused later by a mobile app without any backend changes.

## 1. Install Tesseract OCR

Tesseract is the OCR engine and must be installed on the machine
running the backend (it's a system package, not a Python package).

**Debian / Ubuntu / WSL:**
```bash
sudo apt-get update && sudo apt-get install -y tesseract-ocr
```

**macOS:**
```bash
brew install tesseract
```

**Windows:**
Windows installers can't be applied silently, so install it manually:
1. Download the installer from the official releases page:
   https://github.com/UB-Mannheim/tesseract/wiki
2. Run the installer (the default install path is fine).
3. Either add the install folder (e.g.
   `C:\Program Files\Tesseract-OCR`) to your `PATH`, or set the
   `TESSERACT_CMD` environment variable to the full path of
   `tesseract.exe`:
   ```
   set TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
   ```

You can verify it's installed with:
```bash
tesseract --version
```

> The backend checks for Tesseract automatically on startup
> (`backend/tesseract_setup.py`) and will try to install it for you
> on Linux (`apt-get`) and macOS (`brew`). On Windows it can't install
> silently, so it will print the instructions above and continue —
> OCR requests will fail with a clear error until Tesseract is
> installed.

## 2. Set up the backend

From the `backend/` folder, create a virtual environment and install
the Python dependencies:

**Windows (PowerShell):**
```powershell
cd backend
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 3. Run the server

```bash
python app.py
```

This starts the Flask server on `http://localhost:5000` and also
serves the frontend, so you can just open that URL in a browser.

## 4. Open the app

**On the same computer:** open http://localhost:5000

**On your phone (same Wi-Fi network as the computer running the server):**
1. Find the computer's local IP address:
   - Windows: `ipconfig` (look for "IPv4 Address")
   - macOS/Linux: `ifconfig` or `ip addr` (look for something like `192.168.x.x`)
2. On your phone's browser, go to `http://<that-ip>:5000`
   (e.g. `http://192.168.1.23:5000`)
3. Make sure your phone and computer are on the same Wi-Fi network,
   and that your firewall allows incoming connections on port 5000.

## How to use it

1. Tap **Choose Images** to pick photos/scans (on a phone, this also
   offers your camera). You can select multiple images at once.
2. Thumbnails appear in upload order; use the **‹ ›** buttons to
   reorder them or **×** to remove one.
3. (Optional) Use the **Translate to** dropdown to have the extracted
   text translated — e.g. English → Urdu — instead of keeping the
   original language.
4. Tap **Convert to Word**.
5. The extracted (or translated) text appears on the page so you can
   check it looks right, then tap **Download .docx** to save the
   generated Word document.

The free translation service is occasionally inconsistent (an odd word
or two). If a translation looks off, tap **Translation looks off? Try
again** — it re-translates the same extracted text in a couple of
seconds without re-scanning the images.

If multiple images were uploaded, they're combined into a single
document in upload order, with a page break between each source
image's text. Right-to-left languages (Urdu, Arabic, Persian) are
generated with right-aligned, right-to-left paragraphs so the document
reads correctly in Word.

## API

`POST /api/convert`
- `multipart/form-data` with one or more files under the `images` field
- Optional `target_lang` field (a language code from `GET
  /api/languages`, e.g. `ur`) to translate the extracted text before
  generating the document. Omit it (or send an empty value) to keep
  the original OCR'd text.
- On success, returns JSON:
  ```json
  {
    "pages": ["extracted (or translated) text for image 1", "..."],
    "original_pages": ["extracted text before translation, always present", "..."],
    "filename": "scan-to-doc-<id>.docx",
    "docx_base64": "<the generated .docx file, base64-encoded>",
    "is_rtl": false
  }
  ```
- Returns `{"error": "..."}` (JSON) with a 4xx/5xx status on failure
  (unsupported language, OCR failure, translation failure, etc.)

`POST /api/translate`
- JSON body: `{"pages": ["text 1", "text 2"], "target_lang": "ur"}`
- Re-translates already-extracted text and regenerates the `.docx`,
  without touching images or re-running OCR — used by the "Translation
  looks off? Try again" button, since the free translation service is
  occasionally inconsistent.
- Same response shape as `/api/convert`.

`GET /api/languages`
- Returns the list of supported translation target languages:
  `{"languages": [{"code": "ur", "name": "Urdu"}, ...]}`

`GET /api/health`
- Returns `{"status": "ok"}` — useful for checking the server is up

CORS is enabled on the API, so it can be called from a different
origin (a future mobile app, a different host, etc.) without changes.

## Project structure

```
scan-to-doc/
├── backend/
│   ├── app.py              # Flask server + routes
│   ├── ocr.py               # pytesseract wrapper
│   ├── preprocess.py        # auto-rotate + contrast enhancement before OCR
│   ├── translate.py         # optional text translation (online, text only)
│   ├── docgen.py             # text -> .docx via python-docx (incl. RTL support)
│   ├── tesseract_setup.py   # checks/installs Tesseract at startup
│   ├── uploads/              # temporary image storage (cleaned up after each request)
│   └── output/
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── style.css
└── README.md
```

`preprocess.py` auto-rotates each image upright (using Tesseract's
orientation detection) and stretches contrast before OCR runs. Both
steps are best-effort — if orientation detection fails on a page, the
image is used as-is rather than failing the request. Further
improvements (deskew, denoising, etc.) can slot into the same function
without touching `ocr.py` or `app.py`.

## Notes

- Uploaded images are saved to `backend/uploads/` only for the
  duration of a request and deleted immediately after (success or
  failure). The generated `.docx` is built in memory and streamed
  back directly — nothing is left on disk.
- Supported image types: JPG, PNG, TIFF, BMP, GIF, WEBP.
- Max upload size per request: 50 MB.
- Translation (`target_lang`) requires an internet connection and
  sends the extracted text to a free translation service via the
  `deep-translator` library (Google Translate's public endpoint,
  falling back to MyMemory if that fails) — OCR and image handling
  stay fully offline either way. Leave the language picker on
  "Original text" to avoid any network call.
- The free translation service can occasionally return an inconsistent
  result for the exact same input — this is a known limitation of the
  free/unofficial endpoint, not a bug in the app. Re-translating (via
  the "Try again" button or a fresh conversion) usually resolves it.
