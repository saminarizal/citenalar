"""Parsing dokumen → bagian, paragraf, kalimat (HCV-RAG S1, docs/14 §3).

PDF: pypdfium2 (Apache-2.0/BSD) — teks per halaman; tanpa PyMuPDF (ADR-0007).
DOCX: python-docx (gaya Heading → judul bagian). TXT/MD: paragraf dipisah baris kosong.

Keterbatasan yang diketahui dan dilaporkan sebagai `warnings`:
- PDF hasil scan (tanpa lapisan teks) tidak didukung (belum ada OCR).
- Nomor sitasi superscript di PDF kehilangan format superscript-nya.
- Header/footer berulang dibuang dengan heuristik (baris identik di ≥ 50% halaman).
"""

from __future__ import annotations

import io
import re
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

DocFormat = Literal["pdf", "docx", "txt", "md"]
MAX_BYTES = 50 * 1024 * 1024

REFERENCE_HEADINGS = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+|[IVX]+\.\s+)?"
    r"(references?|reference list|bibliography|daftar pustaka|daftar referensi|referensi|pustaka|"
    r"literature cited|works cited|kepustakaan)\s*:?\s*$",
    re.IGNORECASE,
)
END_OF_REFERENCES = re.compile(
    r"^\s*(?:[A-Z]\.?\s+|\d+\.?\s+)?(appendix|appendices|lampiran|supplementary|acknowledg(e)?ments?|"
    r"ucapan terima kasih|author contributions|biograph(y|ies))\b",
    re.IGNORECASE,
)
_NUMBERED_HEADING = re.compile(r"^\s*(?:\d+(?:\.\d+){0,3}\.?|[IVX]{1,5}\.)\s+[A-Z][^.!?]{1,90}$")
_KNOWN_HEADINGS = re.compile(
    r"^\s*(abstract|abstrak|introduction|pendahuluan|related work|background|tinjauan pustaka|"
    r"methods?|methodology|metode( penelitian)?|materials and methods|results?|hasil( dan pembahasan)?|"
    r"discussion|pembahasan|conclusions?|kesimpulan|keywords?|kata kunci)\s*:?\s*$",
    re.IGNORECASE,
)


class Sentence(BaseModel):
    index: int
    text: str
    section: str | None = None
    section_index: int
    paragraph: int
    page: int | None = None


class Section(BaseModel):
    index: int
    heading: str | None = None
    kind: Literal["body", "references", "back_matter"] = "body"
    page_start: int | None = None
    paragraphs: list[str] = Field(default_factory=list)
    paragraph_pages: list[int | None] = Field(default_factory=list)


class ParsedDocument(BaseModel):
    source_name: str
    format: DocFormat
    pages: int | None = None
    sections: list[Section]
    sentences: list[Sentence]
    reference_lines: list[str] = Field(default_factory=list)  # baris mentah bagian daftar pustaka
    warnings: list[str] = Field(default_factory=list)
    parser: dict[str, str] = Field(default_factory=dict)

    @property
    def body_text(self) -> str:
        return "\n\n".join(p for s in self.sections if s.kind == "body" for p in s.paragraphs)


class DocumentError(ValueError):
    """Dokumen tidak dapat diproses (format, ukuran, rusak)."""


def detect_format(name: str) -> DocFormat:
    ext = Path(name).suffix.lower()
    mapping: dict[str, DocFormat] = {
        ".pdf": "pdf",
        ".docx": "docx",
        ".txt": "txt",
        ".md": "md",
        ".markdown": "md",
    }
    if ext not in mapping:
        raise DocumentError(f"Format '{ext or name}' tidak didukung (PDF, DOCX, TXT, MD).")
    return mapping[ext]


def parse_document(data: bytes, name: str, fmt: DocFormat | None = None) -> ParsedDocument:
    if len(data) > MAX_BYTES:
        raise DocumentError("Dokumen lebih dari 50 MB.")
    fmt = fmt or detect_format(name)
    pages: int | None
    if fmt == "pdf":
        blocks, pages, warnings, parser = _pdf_blocks(data)
    elif fmt == "docx":
        blocks, pages, warnings, parser = _docx_blocks(data)
    else:
        blocks, pages, warnings, parser = _text_blocks(data, markdown=fmt == "md")
    return _assemble(name, fmt, blocks, pages, warnings, parser)


# Blok = (jenis, teks, halaman). jenis: "heading" | "para" | "line" (baris mentah, mis. dari PDF)
Block = tuple[str, str, int | None]


# ---------------------------------------------------------------------------- PDF
def _pdf_blocks(data: bytes) -> tuple[list[Block], int, list[str], dict[str, str]]:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:  # pragma: no cover - paket docs wajib di build produk
        raise DocumentError("Paket parsing PDF (pypdfium2) belum terpasang.") from exc
    try:
        pdf = pdfium.PdfDocument(data)
    except Exception as exc:  # pdfium melempar PdfiumError untuk file rusak/terenkripsi
        raise DocumentError(f"PDF tidak dapat dibuka: {exc}") from exc
    warnings: list[str] = []
    page_lines: list[list[str]] = []
    try:
        for i in range(len(pdf)):
            page = pdf[i]
            tp = page.get_textpage()
            # pdfium menggabungkan kata yang dipenggal di akhir baris dan menandainya dengan U+FFFE
            text = (tp.get_text_range() or "").replace("\ufffe", "").replace("\x02", "")
            tp.close()
            page.close()
            page_lines.append(
                [ln.rstrip() for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
            )
    finally:
        pdf.close()
    n_pages = len(page_lines)
    total_chars = sum(len(ln.strip()) for lines in page_lines for ln in lines)
    if n_pages and total_chars < 40 * n_pages:
        warnings.append(
            "PDF hampir tidak memiliki lapisan teks (kemungkinan hasil scan). OCR belum didukung; "
            "hasil ekstraksi tidak lengkap."
        )
    repeated = _repeated_margin_lines(page_lines)
    if repeated:
        warnings.append(f"{len(repeated)} baris header/footer berulang dibuang.")
    blocks: list[Block] = []
    for pno, lines in enumerate(page_lines, start=1):
        for ln in lines:
            s = ln.strip()
            if not s or s in repeated or re.fullmatch(r"(page\s*)?\d{1,4}(\s*(of|/)\s*\d{1,4})?", s, re.I):
                blocks.append(("blank", "", pno))
                continue
            blocks.append(("line", s, pno))
    warnings.append("Format superscript tidak terbaca dari PDF; sitasi bernomor superscript bisa terlewat.")
    return blocks, n_pages, warnings, {"pdf": f"pypdfium2 {_pdfium_version()}"}


def _pdfium_version() -> str:
    try:
        from pypdfium2 import version

        return str(version.PYPDFIUM_INFO)
    except (ImportError, AttributeError):  # API versi berubah antar rilis
        return "unknown"


def _repeated_margin_lines(page_lines: list[list[str]]) -> set[str]:
    if len(page_lines) < 3:
        return set()
    cnt: Counter[str] = Counter()
    for lines in page_lines:
        nonempty = [ln.strip() for ln in lines if ln.strip()]
        margin = set(nonempty[:2] + nonempty[-2:])
        cnt.update(re.sub(r"\d+", "#", m) for m in margin)
    limit = max(2, int(len(page_lines) * 0.5))
    patterns = {k for k, v in cnt.items() if v >= limit and len(k) < 120}
    out: set[str] = set()
    for lines in page_lines:
        for ln in lines:
            s = ln.strip()
            if s and re.sub(r"\d+", "#", s) in patterns:
                out.add(s)
    return out


# --------------------------------------------------------------------------- DOCX
def _docx_blocks(data: bytes) -> tuple[list[Block], None, list[str], dict[str, str]]:
    try:
        import docx
    except ImportError as exc:  # pragma: no cover
        raise DocumentError("Paket parsing DOCX (python-docx) belum terpasang.") from exc
    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentError(f"DOCX tidak dapat dibuka: {exc}") from exc
    blocks: list[Block] = []
    for p in d.paragraphs:
        text = " ".join(p.text.split())
        style = (p.style.name if p.style is not None else "") or ""
        if not text:
            blocks.append(("blank", "", None))
        elif style.lower().startswith(("heading", "title", "judul")):
            blocks.append(("heading", text, None))
        else:
            blocks.append(("para", text, None))
    warnings = []
    if d.tables:
        warnings.append(f"{len(d.tables)} tabel tidak diproses (teks tabel diabaikan).")
    return blocks, None, warnings, {"docx": "python-docx"}


# ---------------------------------------------------------------------------- TXT/MD
def _text_blocks(data: bytes, markdown: bool) -> tuple[list[Block], None, list[str], dict[str, str]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    blocks: list[Block] = []
    for ln in text.replace("\r\n", "\n").split("\n"):
        s = ln.strip()
        if not s:
            blocks.append(("blank", "", None))
        elif markdown and re.match(r"^#{1,6}\s+", s):
            blocks.append(("heading", re.sub(r"^#{1,6}\s+", "", s).strip(), None))
        else:
            blocks.append(("line", re.sub(r"^[*-]\s+", "", s) if markdown else s, None))
    return blocks, None, [], {"text": "utf-8"}


# ---------------------------------------------------------------------- assembly
def _is_heading_line(s: str) -> bool:
    if REFERENCE_HEADINGS.match(s) or _KNOWN_HEADINGS.match(s):
        return True
    if len(s.split()) <= 4 and END_OF_REFERENCES.match(s) and not s.endswith((".", ",")):
        return True
    if len(s) > 100 or s.endswith((".", ",", ";", ":")):
        return False
    if _NUMBERED_HEADING.match(s) and len(s.split()) <= 12:
        return True
    letters = [c for c in s if c.isalpha()]
    return len(s.split()) <= 8 and len(letters) >= 4 and all(c.isupper() for c in letters)


def _assemble(
    name: str,
    fmt: DocFormat,
    blocks: list[Block],
    pages: int | None,
    warnings: list[str],
    parser: dict[str, str],
) -> ParsedDocument:
    sections: list[Section] = [Section(index=0, heading=None, page_start=1 if pages else None)]
    ref_lines: list[str] = []
    in_refs = False
    buf: list[str] = []
    buf_page: int | None = None

    def flush() -> None:
        nonlocal buf, buf_page
        if buf:
            para = _join_lines(buf)
            if para:
                sections[-1].paragraphs.append(para)
                sections[-1].paragraph_pages.append(buf_page)
        buf, buf_page = [], None

    for kind, text, page in blocks:
        heading = kind == "heading" or (kind == "line" and _is_heading_line(text))
        if in_refs:
            if heading and END_OF_REFERENCES.match(text):
                in_refs = False
            else:
                if kind == "blank":
                    ref_lines.append("")
                else:
                    ref_lines.append(text)
                continue
        if heading:
            flush()
            kind_: Literal["body", "references", "back_matter"]
            if REFERENCE_HEADINGS.match(text):
                kind_ = "references"
                in_refs = True
            elif END_OF_REFERENCES.match(text):
                kind_ = "back_matter"
            else:
                kind_ = "body"
            sections.append(Section(index=len(sections), heading=text, kind=kind_, page_start=page))
            continue
        if kind == "blank":
            flush()
            continue
        if kind == "para":
            flush()
            sections[-1].paragraphs.append(text)
            sections[-1].paragraph_pages.append(page)
            continue
        # baris PDF/TXT: gabung sampai baris kosong atau akhir paragraf yang jelas
        if buf_page is None:
            buf_page = page
        buf.append(text)
        if fmt == "pdf" and _ends_paragraph(text, buf):
            flush()
    flush()
    if sections[0].heading is None and not sections[0].paragraphs:
        sections = sections[1:]
        for i, s in enumerate(sections):
            s.index = i
    ref_section = next((s for s in sections if s.kind == "references"), None)
    if ref_section is not None:
        ref_section.paragraphs = [ln for ln in ref_lines if ln]
        ref_section.paragraph_pages = [None] * len(ref_section.paragraphs)
    if ref_section is None:
        warnings.append("Bagian daftar pustaka tidak ditemukan (judul 'References'/'Daftar Pustaka').")
    sentences = _sentences(sections)
    return ParsedDocument(
        source_name=name,
        format=fmt,
        pages=pages,
        sections=sections,
        sentences=sentences,
        reference_lines=ref_lines,
        warnings=warnings,
        parser=parser,
    )


def _ends_paragraph(line: str, buf: list[str]) -> bool:
    # Baris pendek yang diakhiri tanda baca akhir → kemungkinan akhir paragraf.
    return len(buf) >= 2 and len(line) < 45 and line.endswith((".", "!", "?", ".]", ".)"))


def _join_lines(lines: list[str]) -> str:
    out = ""
    for ln in lines:
        if not out:
            out = ln
        elif out.endswith("-") and ln[:1].islower() and len(out) > 1 and out[-2].isalpha():
            out = out[:-1] + ln  # pemenggalan kata di akhir baris
        else:
            out = f"{out} {ln}"
    return " ".join(out.split())


# -------------------------------------------------------------- sentence splitting
_ABBREV = {
    "al",
    "dkk",
    "e.g",
    "i.e",
    "eg",
    "ie",
    "fig",
    "figs",
    "eq",
    "eqs",
    "no",
    "nos",
    "vs",
    "dr",
    "prof",
    "pp",
    "p",
    "vol",
    "cf",
    "approx",
    "resp",
    "sect",
    "ref",
    "refs",
    "tab",
    "et",
    "mr",
    "mrs",
    "ms",
    "jr",
    "sr",
    "st",
    "ch",
    "ed",
    "eds",
    "hlm",
    "dll",
    "dsb",
    "yth",
    "tsb",
    "spt",
    "dst",
    "inc",
    "ltd",
    "co",
}
_BOUNDARY = re.compile(r"[.!?]+[\"”’)\]]*(?:\s*\[[\d,\s–—-]+\])?\s+(?=[\"“(\[]?[A-Z0-9À-Ý])")


def split_sentences(text: str) -> list[str]:
    """Pemisah kalimat berbasis aturan; tidak memotong 'et al.', 'dkk.', 'Fig. 2', '3.5', 'J. Smith'."""
    out: list[str] = []
    start = 0
    for m in _BOUNDARY.finditer(text):
        end = m.end()
        candidate = text[start : m.start() + 1]
        prev = re.search(r"([A-Za-z][A-Za-z.]*)\.$", text[start : m.start() + 1].rstrip("!?"))
        if prev:
            tok = prev.group(1).lower().rstrip(".")
            if tok in _ABBREV or (len(tok) == 1 and tok.isalpha()):
                continue
        if len(candidate.strip()) < 3:
            continue
        out.append(text[start:end].strip())
        start = end
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def _sentences(sections: list[Section]) -> list[Sentence]:
    out: list[Sentence] = []
    for sec in sections:
        if sec.kind != "body":
            continue
        for pi, para in enumerate(sec.paragraphs):
            for s in split_sentences(para):
                out.append(
                    Sentence(
                        index=len(out),
                        text=s,
                        section=sec.heading,
                        section_index=sec.index,
                        paragraph=pi,
                        page=sec.paragraph_pages[pi] if pi < len(sec.paragraph_pages) else sec.page_start,
                    )
                )
    return out
