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


# Arti status dalam bahasa sehari-hari + tindakan yang disarankan (dipakai legenda laporan). Teks Indonesia sama
# dengan desktop CiteNalar.Application/Verification/StatusGuide.cs dan halaman portal "Arti status".
STATUS_MEANING: dict[str, tuple[str, str]] = {
    "supported": (
        "Sumber menyatakan hal yang Anda klaim.",
        "Tidak perlu tindakan; untuk klaim penting, baca kalimat buktinya.",
    ),
    "unsupported": (
        "Sumber membahas topik yang sama, tetapi tidak menyatakan klaim Anda.",
        "Sesuaikan klaim dengan temuan sumber, atau cari sumber lain.",
    ),
    "contradictory": (
        "Sumber menyatakan kebalikan dari klaim Anda.",
        "Baca sumbernya; perbaiki klaim atau sebutkan bahwa ada temuan yang berbeda.",
    ),
    "invalid_metadata": (
        "Publikasinya ada, tetapi data referensi yang ditulis salah (mis. DOI atau judul).",
        "Perbaiki entri daftar pustaka dengan data dari publikasi yang ditemukan.",
    ),
    "irrelevant_citation": (
        "Publikasinya ada, tetapi topiknya tidak berhubungan dengan klaim.",
        "Cek apakah nomor referensi tertukar; ganti dengan sumber yang membahas klaim ini.",
    ),
    "suspected_fabricated": (
        "Referensi ini kemungkinan tidak ada (minimal dua tanda independen); masih dugaan.",
        "Cari secara manual; bila memang tidak ada, hapus dan ganti dengan sumber yang sah.",
    ),
    "unverified": (
        "Keberadaannya tidak bisa dipastikan oleh sumber yang dipilih. Ini bukan tuduhan.",
        "Periksa ejaan judul/DOI, tambah sumber, atau cek manual.",
    ),
    "insufficient_evidence": (
        "Publikasinya ada, tetapi abstraknya tidak cukup untuk menilai klaim. Ini bukan tuduhan.",
        "Baca teks lengkap sumbernya, terutama bagian hasil.",
    ),
    "error": ("Terjadi galat teknis; item ini belum selesai diperiksa.", "Jalankan verifikasi lagi."),
}
STATUS_MEANING_EN: dict[str, tuple[str, str]] = {
    "supported": (
        "The source states what you claim.",
        "No action needed; for key claims, read the evidence sentence.",
    ),
    "unsupported": (
        "The source covers the same topic but does not state your claim.",
        "Align the claim with the source's findings, or find another source.",
    ),
    "contradictory": (
        "The source states the opposite of your claim.",
        "Read the source; fix the claim or mention the differing finding.",
    ),
    "invalid_metadata": (
        "The publication exists, but the reference data written is wrong (e.g. DOI or title).",
        "Correct the reference entry using the publication that was found.",
    ),
    "irrelevant_citation": (
        "The publication exists, but its topic is unrelated to the claim.",
        "Check whether reference numbers were swapped; replace it with a source on this claim.",
    ),
    "suspected_fabricated": (
        "This reference probably does not exist (at least two independent signs); still a suspicion.",
        "Search for it manually; if it does not exist, remove it and use a legitimate source.",
    ),
    "unverified": (
        "Its existence could not be confirmed by the selected sources. This is not an accusation.",
        "Check the title/DOI spelling, add sources, or check manually.",
    ),
    "insufficient_evidence": (
        "The publication exists, but its abstract is not enough to judge the claim. This is not an accusation.",
        "Read the full text, especially the results.",
    ),
    "error": ("A technical error occurred; this item was not fully checked.", "Run the verification again."),
}


def status_meaning(status: str, lang: Lang = "id") -> tuple[str, str] | None:
    """(arti, tindakan) untuk legenda laporan; None untuk status yang tidak dikenal."""
    return (STATUS_MEANING_EN if lang == "en" else STATUS_MEANING).get(status)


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
