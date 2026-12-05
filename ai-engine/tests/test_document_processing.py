from __future__ import annotations

import io

import pytest

from app.document_processing import DocumentError, detect_format, parse_document, split_sentences


def _pdf(pages: list[list[str]]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for lines in pages:
        y = 800
        for ln in lines:
            if ln:
                c.drawString(60, y, ln)
            y -= 16
        c.showPage()
    c.save()
    return buf.getvalue()


def _docx(paragraphs: list[tuple[str, str | None]]) -> bytes:
    import docx

    d = docx.Document()
    for text, style in paragraphs:
        if style:
            d.add_heading(text, level=1)
        else:
            d.add_paragraph(text)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_sentence_splitter_respects_academic_abbreviations() -> None:
    t = (
        "Deep models work well (LeCun et al., 2015). However, Fig. 2 shows a 3.5% drop, e.g. in noisy data [3]. "
        "J. Smith disagreed.[4] Menurut Putra dkk. hasilnya stabil. Ya."
    )
    assert split_sentences(t) == [
        "Deep models work well (LeCun et al., 2015).",
        "However, Fig. 2 shows a 3.5% drop, e.g. in noisy data [3].",
        "J. Smith disagreed.[4]",
        "Menurut Putra dkk. hasilnya stabil.",
        "Ya.",
    ]


def test_markdown_sections_and_references() -> None:
    md = b'# Judul\n\n## Pendahuluan\n\nKalimat pertama [1]. Kalimat kedua.\n\n## Daftar Pustaka\n\n[1] A. B, "T one," X, 2020.\n'
    d = parse_document(md, "a.md")
    kinds = [(s.heading, s.kind) for s in d.sections]
    assert ("Pendahuluan", "body") in kinds and ("Daftar Pustaka", "references") in kinds
    assert [s.text for s in d.sentences] == ["Kalimat pertama [1].", "Kalimat kedua."]
    assert d.reference_lines[1] == '[1] A. B, "T one," X, 2020.'
    assert d.warnings == []


def test_missing_reference_section_is_reported() -> None:
    d = parse_document(b"Just text without references.", "x.txt")
    assert any("daftar pustaka" in w.lower() for w in d.warnings)


def test_docx_headings_from_styles() -> None:
    data = _docx(
        [("Introduction", "h"), ("Claim one [1]. Claim two.", None), ("References", "h"), ("[1] Ref.", None)]
    )
    d = parse_document(data, "paper.docx")
    assert [s.kind for s in d.sections] == ["body", "references"]
    assert len(d.sentences) == 2 and d.reference_lines == ["[1] Ref."]


def test_pdf_text_headers_hyphenation_and_pages() -> None:
    header = "Journal of Tests 2026"
    p1 = [
        header,
        "1 Introduction",
        "Deep learning methods are widely used in vision and lan-",
        "guage tasks [1]. They require data.",
        "",
        "Short end line.",
        "1",
    ]
    p2 = [
        header,
        "Results improved after training [2].",
        "",
        "References",
        '[1] Y. LeCun, "Deep learning," Nature, 2015.',
        '[2] A. Smith, "Training," Venue, 2020.',
        "2",
    ]
    p3 = [header, "Appendix", "Extra material.", "3"]
    d = parse_document(_pdf([p1, p2, p3]), "paper.pdf")
    assert d.pages == 3
    texts = [s.text for s in d.sentences]
    assert "Deep learning methods are widely used in vision and language tasks [1]." in texts
    assert all(header not in t for t in texts)
    assert any("header/footer" in w for w in d.warnings)
    refs = [ln for ln in d.reference_lines if ln]
    assert refs == ['[1] Y. LeCun, "Deep learning," Nature, 2015.', '[2] A. Smith, "Training," Venue, 2020.']
    assert next(s for s in d.sentences if "Results" in s.text).page == 2
    assert [s.kind for s in d.sections][-1] == "back_matter"


def test_scanned_like_pdf_warns() -> None:
    d = parse_document(_pdf([[], []]), "scan.pdf")
    assert any("scan" in w for w in d.warnings)


@pytest.mark.parametrize("name", ["x.exe", "noext"])
def test_unsupported_format(name: str) -> None:
    with pytest.raises(DocumentError):
        detect_format(name)


def test_corrupt_pdf_is_a_document_error() -> None:
    with pytest.raises(DocumentError):
        parse_document(b"%PDF-1.4 not really", "bad.pdf")
