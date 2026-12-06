"""Penjelasan template deterministik (HCV-RAG S6 mode `template`, docs/14 §9).

Penjelasan dibuat SETELAH keputusan dan hanya menjelaskan sinyal yang ada; tidak mengubah status.
Teks reproducible 100% (tanpa model generatif).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.decision_engine import Decision, SupportSignals
from app.metadata_verification import MetadataVerification

Lang = Literal["id", "en"]

_STATUS: dict[str, dict[Lang, str]] = {
    "supported": {"id": "Didukung", "en": "Supported"},
    "unsupported": {"id": "Tidak didukung", "en": "Unsupported"},
    "contradictory": {"id": "Bertentangan", "en": "Contradictory"},
    "invalid_metadata": {"id": "Metadata tidak valid", "en": "Invalid metadata"},
    "irrelevant_citation": {"id": "Sitasi tidak relevan", "en": "Irrelevant citation"},
    "suspected_fabricated": {"id": "Diduga fabrikasi", "en": "Suspected fabricated"},
    "unverified": {"id": "Tidak terverifikasi", "en": "Unverified"},
    "insufficient_evidence": {"id": "Bukti tidak cukup", "en": "Insufficient evidence"},
}


class Explanation(BaseModel):
    mode: Literal["template"] = "template"
    lang: Lang
    status_label: str
    text: str
    points: list[str]


def status_label(status: str, lang: Lang = "id") -> str:
    return _STATUS.get(status, {"id": status, "en": status})[lang]


def explain(
    decision: Decision,
    meta: MetadataVerification,
    support: SupportSignals | None = None,
    lang: Lang = "id",
) -> Explanation:
    id_ = lang == "id"
    pts: list[str] = []
    m = meta.matched
    if meta.existence == "found" and m is not None:
        how = {
            "doi": "DOI",
            "title": "judul" if id_ else "title",
            "raw": "teks referensi" if id_ else "reference text",
        }
        via = how.get(meta.match_method or "", "")
        src = ", ".join(m.sources)
        pts.append(
            f"Publikasi ditemukan melalui {via} di {src}: “{m.title}” ({m.year})."
            if id_
            else f"Publication found via {via} in {src}: “{m.title}” ({m.year})."
        )
    elif meta.existence == "not_found":
        asked = sorted({a.provider for a in meta.attempts if a.outcome in ("found", "not_found")})
        pts.append(
            f"Tidak ditemukan di sumber yang menjawab ({', '.join(asked)}). Ini tidak otomatis berarti palsu."
            if id_
            else f"Not found in the sources that responded ({', '.join(asked)}). This does not by itself mean fabricated."
        )
    else:
        pts.append(
            "Tidak ada sumber yang dapat dihubungi; keberadaan tidak dapat diperiksa."
            if id_
            else "No source could be reached; existence could not be checked."
        )
    for f in decision.findings:
        if f.type.startswith(("indicator_", "metadata_", "notice_")):
            pts.append(f.detail)
    if decision.support_assessed and support is not None:
        scope = {
            "abstract": "abstrak" if id_ else "abstract",
            "fulltext": "teks lengkap open access" if id_ else "open-access full text",
            "user_document": "dokumen dari pengguna" if id_ else "user-provided document",
            "none": "-",
        }[support.evidence_scope]
        if support.entail is not None and support.contradict is not None:
            pts.append(
                f"Bukti dinilai dari {scope} ({support.evidence_count} potongan); NLI: entailment "
                f"{support.entail:.2f}, contradiction {support.contradict:.2f}."
                if id_
                else f"Evidence assessed from the {scope} ({support.evidence_count} passages); NLI: entailment "
                f"{support.entail:.2f}, contradiction {support.contradict:.2f}."
            )
        if support.relevance is not None:
            pts.append(
                f"Kemiripan semantik klaim–publikasi {support.relevance:.2f} (kemiripan bukan bukti kebenaran)."
                if id_
                else f"Claim–publication semantic similarity {support.relevance:.2f} (similarity is not evidence of truth)."
            )
    elif meta.existence == "found":
        pts.append(
            "Dukungan isi terhadap klaim belum dinilai (tidak ada teks bukti atau NLI belum dijalankan)."
            if id_
            else "Content support for the claim was not assessed (no evidence text or NLI not run)."
        )
    if decision.confidence is not None:
        pts.append(
            f"Margin keputusan {decision.confidence:.2f} (belum dikalibrasi; bukan probabilitas)."
            if id_
            else f"Decision margin {decision.confidence:.2f} (uncalibrated; not a probability)."
        )
    if decision.thresholds.provisional:
        pts.append(
            f"Ambang profil {decision.thresholds.profile} masih sementara (belum ditetapkan dari validation set)."
            if id_
            else f"Threshold profile {decision.thresholds.profile} is provisional (not yet fitted on a validation set)."
        )
    label = status_label(decision.final_status, lang)
    head = f"Status: {label}."
    if decision.secondary_status:
        head += (
            f" Penilaian dukungan: {status_label(decision.secondary_status, lang)}."
            if id_
            else f" Support assessment: {status_label(decision.secondary_status, lang)}."
        )
    return Explanation(lang=lang, status_label=label, text=" ".join([head, *pts]), points=pts)
