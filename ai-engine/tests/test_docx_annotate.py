"""Komentar Word pada salinan naskah DOCX. Teks naskah uji sintetis."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import docx
import pytest
from fastapi.testclient import TestClient

from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token
from app.document_processing import DocumentError
from app.reporting.docx_annotate import DocxAnnotation, annotate_docx, annotated_filename

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _naskah() -> bytes:
    d = docx.Document()
    d.add_paragraph("Bab 2 Tinjauan pustaka")
    p = d.add_paragraph()
    # Penanda "[3]" sengaja terbelah di dua run, dan run pertama tebal.
    p.add_run("Model surrogate mempercepat ").bold = True
    p.add_run("simulasi morfodinamika [3")
    p.add_run("]. Kalimat lain tanpa sitasi.")
    d.add_paragraph("Active  learning  mengurangi\tjumlah sampel berlabel (Santos, 2019).")
    t = d.add_table(rows=1, cols=1)
    t.cell(0, 0).paragraphs[0].add_run("Klaim di tabel [7].")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _anchored(data: bytes) -> dict[str, str]:
    """comment text → teks yang ditandai komentar itu."""
    d = docx.Document(io.BytesIO(data))
    texts = {c.comment_id: c.text for c in d.comments}
    body = d.element.body
    out: dict[str, str] = {}
    open_ids: set[str] = set()
    for el in body.iter():
        tag = el.tag
        if tag == W + "commentRangeStart":
            open_ids.add(el.get(W + "id"))
        elif tag == W + "commentRangeEnd":
            open_ids.discard(el.get(W + "id"))
        elif tag == W + "t" and el.text:
            for cid in open_ids:
                key = texts[int(cid)]
                out[key] = out.get(key, "") + el.text
    return out


def test_comment_is_anchored_exactly_on_marker_across_runs() -> None:
    out, rep = annotate_docx(
        _naskah(),
        [
            DocxAnnotation(
                claim="Model surrogate mempercepat simulasi morfodinamika [3].",
                marker="[3]",
                text="CiteNalar: Bukti tidak cukup\nAbstrak tidak menyebut kecepatan simulasi.",
            )
        ],
    )
    assert rep.placed == 1 and rep.placements[0].anchor == "marker"
    anchored = _anchored(out)
    assert list(anchored.values()) == ["[3]"]
    d = docx.Document(io.BytesIO(out))
    c = next(iter(d.comments))
    assert c.author == "CiteNalar" and len(c.paragraphs) == 2
    # format dan teks paragraf tidak berubah
    p = d.paragraphs[1]
    assert p.text == "Model surrogate mempercepat simulasi morfodinamika [3]. Kalimat lain tanpa sitasi."
    assert p.runs[0].bold is True


def test_whitespace_and_quotes_are_folded_and_sentence_used_without_marker() -> None:
    out, rep = annotate_docx(
        _naskah(),
        [DocxAnnotation(claim="Active learning mengurangi jumlah sampel berlabel", text="Perlu ditinjau")],
    )
    assert rep.placements[0].anchor == "sentence"
    assert "Active  learning" in next(iter(_anchored(out).values()))


def test_split_run_keeps_bold_on_both_parts() -> None:
    out, _ = annotate_docx(
        _naskah(),
        [DocxAnnotation(claim="Model surrogate mempercepat simulasi", marker="surrogate", text="x")],
    )
    # run kosong = run referensi komentar yang disisipkan Word/python-docx setelah rentang
    runs = [r for r in docx.Document(io.BytesIO(out)).paragraphs[1].runs if r.text]
    assert [r.text for r in runs[:3]] == ["Model ", "surrogate", " mempercepat "]
    assert all(r.bold for r in runs[:3])


def test_table_paragraph_document_comment_and_not_found() -> None:
    out, rep = annotate_docx(
        _naskah(),
        [
            DocxAnnotation(claim="Klaim di tabel [7].", marker="[7]", text="tabel"),
            DocxAnnotation(claim=None, text="Ringkasan CiteNalar"),
            DocxAnnotation(claim="Kalimat ini tidak ada di naskah sama sekali.", marker="[9]", text="hilang"),
        ],
    )
    assert [p.anchor for p in rep.placements] == ["marker", "document", None]
    assert rep.placed == 2 and rep.not_found == 1
    anchored = _anchored(out)
    assert anchored["tabel"] == "[7]"
    assert anchored["Ringkasan CiteNalar"] == "Bab 2 Tinjauan pustaka"
    assert "hilang" not in anchored


def test_input_bytes_are_not_modified_and_bad_file_is_rejected() -> None:
    src = _naskah()
    before = bytes(src)
    annotate_docx(src, [DocxAnnotation(claim="Klaim di tabel", text="x")])
    assert src == before
    with pytest.raises(DocumentError):
        annotate_docx(b"bukan docx", [DocxAnnotation(text="x")])


def test_filename() -> None:
    assert annotated_filename("Bab 2: Tinjauan.DOCX") == "Bab 2 Tinjauan (CiteNalar).docx"
    assert annotated_filename(".docx") == "naskah (CiteNalar).docx"


def test_api_annotates_only_docx_inside_data_dir(tmp_path: Path) -> None:
    settings = EngineSettings(data_dir=tmp_path)
    token = new_session_token()
    app = create_app(settings, token, ["127.0.0.1"])
    docs = tmp_path / "documents"
    docs.mkdir()
    original = _naskah()
    (docs / "naskah.docx").write_bytes(original)
    (docs / "naskah.txt").write_text("teks")
    h = {"Authorization": f"Bearer {token}"}
    body = {
        "path": "documents/naskah.docx",
        "annotations": [{"claim": "Klaim di tabel [7].", "marker": "[7]", "text": "ok"}],
    }
    with TestClient(app, base_url="http://127.0.0.1") as c:
        r = c.post("/v1/documents/annotate", json=body, headers=h)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["filename"] == "naskah (CiteNalar).docx" and j["report"]["placed"] == 1
        assert _anchored(base64.b64decode(j["content_base64"])) == {"ok": "[7]"}
        assert (docs / "naskah.docx").read_bytes() == original  # aslinya tidak ditulis ulang
        r = c.post("/v1/documents/annotate", json={**body, "path": "documents/naskah.txt"}, headers=h)
        assert r.status_code == 400 and "docx" in r.text.lower()
        r = c.post("/v1/documents/annotate", json={**body, "path": "../luar.docx"}, headers=h)
        assert r.status_code == 400
        r = c.post("/v1/documents/annotate", json=body)
        assert r.status_code == 401
