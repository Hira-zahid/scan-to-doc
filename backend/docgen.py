"""Generates a .docx file from extracted OCR text using python-docx."""

from io import BytesIO
from typing import List

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml.shared import OxmlElement


def build_docx(page_texts: List[str], rtl: bool = False) -> BytesIO:
    """Build a .docx document from a list of per-image text blocks.

    Each entry in page_texts corresponds to one source image, in
    upload order. A Word page break is inserted between the content
    of each image (but not after the last one). Blank lines within a
    page's text start a new paragraph; single newlines are kept as
    line breaks within the same paragraph.

    Pass rtl=True for right-to-left languages (e.g. Urdu, Arabic) so
    paragraphs are right-aligned and marked right-to-left — otherwise
    Word renders the translated script left-aligned, which reads wrong.

    Returns an in-memory BytesIO stream positioned at the start,
    ready to be sent to a client or written to disk.
    """
    document = Document()

    for index, text in enumerate(page_texts):
        _add_text_as_paragraphs(document, text, rtl)

        is_last_page = index == len(page_texts) - 1
        if not is_last_page:
            document.add_page_break()

    buffer = BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return buffer


def _add_text_as_paragraphs(document: Document, text: str, rtl: bool) -> None:
    if not text.strip():
        paragraph = document.add_paragraph("")
        if rtl:
            _set_paragraph_rtl(paragraph)
        return

    blocks = text.replace("\r\n", "\n").split("\n\n")
    for block in blocks:
        lines = [line for line in block.split("\n")]
        paragraph = document.add_paragraph()
        for i, line in enumerate(lines):
            if i > 0:
                break_run = paragraph.add_run()
                break_run.add_break()
                if rtl:
                    break_run.font.rtl = True
            run = paragraph.add_run(line)
            if rtl:
                run.font.rtl = True
        if rtl:
            _set_paragraph_rtl(paragraph)


def _set_paragraph_rtl(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_pr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    p_pr.append(bidi)
