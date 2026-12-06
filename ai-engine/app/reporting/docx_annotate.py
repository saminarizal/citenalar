"""Tempelkan hasil verifikasi sebagai komentar Word pada salinan naskah DOCX pengguna.

Naskah asli tidak pernah diubah: fungsi ini menerima byte, mengembalikan byte baru. Setiap anotasi ditempel
pada penanda sitasinya (mis. "[3]" atau "(Santos, 2019)") di dalam kalimat klaim; bila penanda tidak
ditemukan, pada seluruh kalimat; bila kalimat tidak ditemukan, anotasi dilaporkan sebagai `not_found`
dan tidak ditempel di tempat lain (tidak ada tebakan lokasi).

Isi komentar disusun oleh pemanggil (aplikasi desktop); modul ini hanya mencari lokasi dan menempel.
"""

from __future__ import annotations

import copy
import io
import re
from collections.abc import Iterator, Sequence
from typing import Literal

from pydantic import BaseModel, Field

from app.document_processing import DocumentError

Anchor = Literal["marker", "sentence", "paragraph", "document"]

# Elemen anak run yang aman dipecah lewat `Run.text` (tab dan baris baru dipulihkan oleh python-docx).
_SIMPLE = {"rPr", "t", "tab", "br", "cr", "noBreakHyphen", "softHyphen"}
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', " ": " "})
_FALLBACK_CHARS = 60


class DocxAnnotation(BaseModel):
    claim: str | None = Field(default=None, max_length=4000)  # None = komentar untuk seluruh dokumen
    marker: str | None = Field(default=None, max_length=200)
    text: str = Field(min_length=1, max_length=4000)  # baris dipisah "\n" menjadi paragraf komentar


class AnnotationPlacement(BaseModel):
    index: int
    anchor: Anchor | None  # None = tidak ditemukan
    paragraph: int | None = None


class AnnotateReport(BaseModel):
    placed: int
    not_found: int
    placements: list[AnnotationPlacement]


def _norm(raw: str) -> tuple[str, list[int]]:
    """Lipat spasi dan tanda kutip; kembalikan teks ternormalisasi + indeks raw untuk setiap karakternya."""
    out: list[str] = []
    idx: list[int] = []
    prev_space = True
    for i, ch in enumerate(raw.translate(_QUOTES)):
        if ch.isspace():
            if prev_space:
                continue
            out.append(" ")
            idx.append(i)
            prev_space = True
        else:
            out.append(ch)
            idx.append(i)
            prev_space = False
    while out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def _segments(paragraph: object) -> list[tuple[object, str, bool]]:
    """(run, teks, bisa_dipecah) berurutan, termasuk run di dalam hyperlink (tidak dipecah)."""
    from docx.text.hyperlink import Hyperlink
    from docx.text.run import Run

    segs: list[tuple[object, str, bool]] = []
    for item in paragraph.iter_inner_content():  # type: ignore[attr-defined]
        if isinstance(item, Run):
            tags = {c.tag.rsplit("}", 1)[-1] for c in item._r}
            segs.append((item, item.text, tags <= _SIMPLE))
        elif isinstance(item, Hyperlink):
            for r in item.runs:
                segs.append((r, r.text, False))
    return segs


def _split(run: object, k: int) -> object:
    """Pecah run pada offset k; kembalikan run kedua (teks[k:]). Format (rPr) disalin."""
    from docx.text.run import Run

    r = run._r  # type: ignore[attr-defined]
    text = run.text  # type: ignore[attr-defined]
    new = copy.deepcopy(r)
    r.addnext(new)
    second = Run(new, run._parent)  # type: ignore[attr-defined]
    run.text = text[:k]  # type: ignore[attr-defined]
    second.text = text[k:]
    return second


def _isolate(paragraph: object, a: int, b: int) -> list[object]:
    """Run yang tepat menutupi [a, b) pada teks paragraf; pecah run sederhana di batasnya."""
    for boundary in (a, b):
        pos = 0
        for run, text, simple in _segments(paragraph):
            end = pos + len(text)
            if pos < boundary < end and simple:
                _split(run, boundary - pos)
                break
            pos = end
    runs: list[object] = []
    pos = 0
    for run, text, _ in _segments(paragraph):
        end = pos + len(text)
        if text and pos < b and end > a:  # bertumpang tindih; run hyperlink ikut utuh
            runs.append(run)
        pos = end
    return runs


def _find(norm_para: str, claim: str) -> tuple[int, int] | None:
    c, _ = _norm(claim)
    if not c:
        return None
    i = norm_para.find(c)
    if i >= 0:
        return i, i + len(c)
    # Fallback: kalimat bisa sedikit berbeda (pemecahan kalimat, spasi); cocokkan awal ATAU akhir saja.
    if len(c) > _FALLBACK_CHARS:
        head, tail = c[:_FALLBACK_CHARS], c[-_FALLBACK_CHARS:]
        i = norm_para.find(head)
        if i >= 0:
            j = norm_para.find(tail, i)
            return (i, j + len(tail)) if j >= 0 else (i, min(len(norm_para), i + len(c)))
        j = norm_para.find(tail)
        if j >= 0:
            return max(0, j + len(tail) - len(c)), j + len(tail)
    return None


def _paragraphs(doc: object) -> Iterator[object]:
    yield from doc.paragraphs  # type: ignore[attr-defined]
    for t in doc.tables:  # type: ignore[attr-defined]
        for row in t.rows:
            for cell in row.cells:
                yield from cell.paragraphs


def annotate_docx(
    data: bytes, annotations: Sequence[DocxAnnotation], author: str = "CiteNalar", initials: str = "CN"
) -> tuple[bytes, AnnotateReport]:
    try:
        import docx
    except ImportError as exc:  # pragma: no cover
        raise DocumentError("Paket python-docx belum terpasang.") from exc
    try:
        doc = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentError(f"DOCX tidak dapat dibuka: {exc}") from exc

    paras = list(_paragraphs(doc))
    placements: list[AnnotationPlacement] = []
    for n, ann in enumerate(annotations):
        lines = [ln for ln in ann.text.split("\n")] or [ann.text]
        target: tuple[int, list[object], Anchor] | None = None
        if ann.claim is None:
            for pi, p in enumerate(paras):
                segs = [s for s in _segments(p) if s[1].strip()]
                if segs:
                    target = (pi, [segs[0][0]], "document")
                    break
        else:
            for pi, p in enumerate(paras):
                raw = "".join(t for _, t, _ in _segments(p))
                norm, idx = _norm(raw)
                hit = _find(norm, ann.claim)
                if hit is None:
                    continue
                s, e = idx[hit[0]], idx[hit[1] - 1] + 1
                anchor: Anchor = "sentence"
                if ann.marker:
                    m = raw.find(ann.marker, s, e + len(ann.marker))
                    if m < 0:
                        m = raw.find(ann.marker, s)
                        m = m if 0 <= m <= e else -1
                    if m >= 0:
                        s, e, anchor = m, m + len(ann.marker), "marker"
                runs = _isolate(p, s, e)
                if not runs:
                    runs, anchor = [r for r, t, _ in _segments(p) if t], "paragraph"
                if runs:
                    target = (pi, runs, anchor)
                    break
        if target is None:
            placements.append(AnnotationPlacement(index=n, anchor=None))
            continue
        pi, runs, anchor = target
        comment = doc.add_comment(runs, text=lines[0], author=author, initials=initials)  # type: ignore[arg-type]
        for ln in lines[1:]:
            comment.add_paragraph(ln)
        placements.append(AnnotationPlacement(index=n, anchor=anchor, paragraph=pi))

    out = io.BytesIO()
    doc.save(out)
    placed = sum(p.anchor is not None for p in placements)
    return out.getvalue(), AnnotateReport(
        placed=placed, not_found=len(placements) - placed, placements=placements
    )


def annotated_filename(name: str) -> str:
    stem = re.sub(r"\.docx$", "", name, flags=re.IGNORECASE)
    stem = re.sub(r"[^\w .-]+", "", stem).strip() or "naskah"
    return f"{stem} (CiteNalar).docx"
