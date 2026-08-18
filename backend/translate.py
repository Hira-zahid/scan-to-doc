"""Optional text translation, run after OCR when the caller requests a
target language other than the source.

Only the extracted text is sent out for translation — never the source
images — and only when a target language is explicitly requested. OCR
and everything else in the pipeline stays fully offline.

Translation uses free, keyless services (no paid API, no account):
Google Translate's public web endpoint as the primary, falling back to
MyMemory if Google's endpoint fails outright after retries.
"""

import time

from deep_translator import GoogleTranslator, MyMemoryTranslator

# Target languages offered by the API/frontend. Keep this modest and
# curated rather than exhaustive — it's the whitelist validated against
# on the backend, and the frontend mirrors it for the language picker.
SUPPORTED_LANGUAGES = {
    "ur": "Urdu",
    "ar": "Arabic",
    "hi": "Hindi",
    "fa": "Persian",
    "fr": "French",
    "es": "Spanish",
    "de": "German",
    "zh-CN": "Chinese (Simplified)",
    "ru": "Russian",
    "pt": "Portuguese",
    "tr": "Turkish",
    "bn": "Bengali",
}

# MyMemory (the fallback service) needs locale-qualified codes rather
# than the plain codes Google/our API use.
_MYMEMORY_TARGETS = {
    "ur": "ur-PK",
    "ar": "ar-SA",
    "hi": "hi-IN",
    "fa": "fa-IR",
    "fr": "fr-FR",
    "es": "es-ES",
    "de": "de-DE",
    "zh-CN": "zh-CN",
    "ru": "ru-RU",
    "pt": "pt-PT",
    "tr": "tr-TR",
    "bn": "bn-IN",
}
_MYMEMORY_SOURCE = "en-US"  # OCR output is assumed to be English.

# Languages that read right-to-left, so callers can format the
# document/preview accordingly.
RTL_LANGUAGES = {"ar", "ur", "fa", "he"}

# Google Translate's free web endpoint caps requests at ~5000 characters.
_MAX_CHUNK_CHARS = 4500

# The free/unofficial translation endpoints occasionally have transient
# hiccups (timeouts, connection resets). Retry a couple of times before
# falling back / giving up, so one flaky call doesn't fail the whole
# conversion.
_MAX_RETRIES = 2
_RETRY_DELAY_SECONDS = 1.5


class TranslationError(Exception):
    """Raised when translating extracted text fails."""


def translate_text(text: str, target_lang: str) -> str:
    """Translate text into target_lang, preserving paragraph breaks.

    Text is translated one paragraph block at a time (blocks are
    separated by a blank line, matching how docgen splits paragraphs)
    so a single long page doesn't exceed the translation service's
    per-request length limit, and so formatting stays intact.
    """
    if not text.strip():
        return text

    blocks = text.split("\n\n")
    translated_blocks = [
        _translate_block(block, target_lang) if block.strip() else block
        for block in blocks
    ]
    return "\n\n".join(translated_blocks)


def _translate_block(block: str, target_lang: str) -> str:
    if len(block) <= _MAX_CHUNK_CHARS:
        return _translate_chunk(block, target_lang)

    chunks = _split_into_chunks(block, _MAX_CHUNK_CHARS)
    return " ".join(_translate_chunk(chunk, target_lang) for chunk in chunks)


def _translate_chunk(chunk: str, target_lang: str) -> str:
    try:
        return _retry(
            lambda: GoogleTranslator(source="auto", target=target_lang).translate(
                chunk
            )
        )
    except Exception as google_error:
        mymemory_target = _MYMEMORY_TARGETS.get(target_lang)
        if not mymemory_target:
            raise TranslationError(f"Translation failed: {google_error}") from google_error

        try:
            return _retry(
                lambda: MyMemoryTranslator(
                    source=_MYMEMORY_SOURCE, target=mymemory_target
                ).translate(chunk)
            )
        except Exception as mymemory_error:
            raise TranslationError(
                f"Translation failed: {mymemory_error}"
            ) from mymemory_error


def _retry(call) -> str:
    last_error = None
    for attempt in range(_MAX_RETRIES + 1):
        try:
            return call() or ""
        except Exception as exc:
            last_error = exc
            if attempt < _MAX_RETRIES:
                time.sleep(_RETRY_DELAY_SECONDS)
    raise last_error


def _split_into_chunks(text: str, max_chars: int) -> list:
    words = text.split(" ")
    chunks = []
    current = []
    current_len = 0

    for word in words:
        added_len = len(word) + (1 if current else 0)
        if current_len + added_len > max_chars and current:
            chunks.append(" ".join(current))
            current = [word]
            current_len = len(word)
        else:
            current.append(word)
            current_len += added_len

    if current:
        chunks.append(" ".join(current))

    return chunks
