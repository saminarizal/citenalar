"""Decision engine HCV-RAG (docs/14 §5, CN-045). Aturan berurutan, deterministik, dapat ditelusuri.

Prinsip: "tidak ditemukan bukti" ≠ "klaim salah"; "tidak ditemukan di sumber" ≠ "palsu".
SUSPECTED_FABRICATED butuh ≥ 2 indikator independen. Ambang di `DecisionThresholds` adalah
placeholder (`provisional=True`) sampai ditetapkan dari validation set; confidence tidak dikalibrasi
(`calibrated=False`) dan tidak boleh ditampilkan sebagai probabilitas.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.metadata_verification import MetadataVerification, Severity, severity_at_least

Status = Literal[
    "supported",
    "unsupported",
    "contradictory",
    "invalid_metadata",
    "irrelevant_citation",
    "suspected_fabricated",
    "unverified",
    "insufficient_evidence",
]
EvidenceScope = Literal["none", "abstract", "fulltext", "user_document"]
STRONG_INDICATORS = {"I1", "I2", "I3", "I4", "I5"}


class DecisionThresholds(BaseModel):
    profile: str = "default-v0"
    provisional: bool = True
    invalid_metadata_min_severity: Severity = "critical"
    fabrication_min_indicators: int = 2
    tau_irrelevant: float = 0.25  # relevansi semantik klaim↔judul+abstrak
    tau_retrieval: float = 0.30  # skor retrieval evidence terbaik (ternormalisasi 0-1)
    tau_entail: float = 0.50
    tau_contra: float = 0.50
    tau_abstain: float = 0.10  # margin minimum agar keputusan dukungan tidak diabstain


class SupportSignals(BaseModel):
    """Sinyal tahap S3–S5. Belum ada (None) = dukungan belum dinilai."""

    evidence_scope: EvidenceScope = "none"
    evidence_count: int = 0
    relevance: float | None = None
    max_retrieval_score: float | None = None
    entail: float | None = None
    neutral: float | None = None
    contradict: float | None = None
    models: dict[str, str] = Field(default_factory=dict)


class Finding(BaseModel):
    type: str
    severity: Literal["info", "warning", "error"]
    detail: str


class Decision(BaseModel):
    final_status: Status
    secondary_status: Status | None = None
    support_status: Status | None = None
    support_assessed: bool = False
    confidence: float | None = None
    calibrated: bool = False
    rules_fired: list[str]
    findings: list[Finding] = Field(default_factory=list)
    thresholds: DecisionThresholds


def fabrication_count(meta: MetadataVerification) -> tuple[int, int]:
    """(indikator kuat berbeda, indikator lemah I6)."""
    codes = {i.code for i in meta.indicators}
    return len(codes & STRONG_INDICATORS), int("I6" in codes)


def decide(
    meta: MetadataVerification,
    support: SupportSignals | None = None,
    th: DecisionThresholds | None = None,
) -> Decision:
    th = th or DecisionThresholds()
    rules: list[str] = []
    findings = _metadata_findings(meta)

    # R1 — tidak ada sumber yang menjawab
    if meta.coverage == "none" or meta.existence == "unknown":
        rules.append("R1:no_provider_coverage")
        return Decision(final_status="unverified", rules_fired=rules, findings=findings, thresholds=th)

    # R2 — tidak ditemukan
    if meta.existence == "not_found":
        strong, weak = fabrication_count(meta)
        # ≥ N indikator independen, minimal satu kuat (I6 heuristik berbobot rendah tak cukup sendiri)
        if strong >= 1 and strong + weak >= th.fabrication_min_indicators:
            rules.append(f"R2a:fabrication_indicators(strong={strong},weak={weak})")
            return Decision(
                final_status="suspected_fabricated", rules_fired=rules, findings=findings, thresholds=th
            )
        rules.append(f"R2b:not_found_insufficient_indicators(strong={strong},weak={weak})")
        findings.append(
            Finding(
                type="not_found",
                severity="warning",
                detail="Referensi tidak ditemukan di sumber yang menjawab; indikator fabrikasi < 2 sehingga "
                "status = tidak terverifikasi (bukan palsu).",
            )
        )
        return Decision(final_status="unverified", rules_fired=rules, findings=findings, thresholds=th)

    # R3 — metadata salah berat: status final, tetapi dukungan tetap dinilai sebagai status sekunder
    invalid = severity_at_least(meta.severity, th.invalid_metadata_min_severity)
    if invalid:
        rules.append(f"R3:metadata_severity={meta.severity}")

    support_status, confidence, assessed, srules = _support(support, th)
    rules.extend(srules)
    if (
        support is not None
        and support.entail is not None
        and support.contradict is not None
        and support.entail >= th.tau_entail
        and support.contradict >= th.tau_contra
    ):
        findings.append(
            Finding(
                type="conflicting_evidence",
                severity="warning",
                detail=f"Sebagian bukti mendukung (entailment {support.entail:.2f}) dan sebagian "
                f"bertentangan (contradiction {support.contradict:.2f}); tinjau potongan bukti manual.",
            )
        )
    if invalid:
        return Decision(
            final_status="invalid_metadata",
            secondary_status=support_status,
            support_status=support_status,
            support_assessed=assessed,
            confidence=meta.match_score,
            rules_fired=rules,
            findings=findings,
            thresholds=th,
        )
    return Decision(
        final_status=support_status,
        support_status=support_status,
        support_assessed=assessed,
        confidence=confidence,
        rules_fired=rules,
        findings=findings,
        thresholds=th,
    )


def decide_support(support: SupportSignals | None, th: DecisionThresholds | None = None) -> Decision:
    """Hanya tahap dukungan (R4–R8), tanpa metadata. Dipakai rekomendasi sitasi: kandidat berasal dari
    hasil pencarian sumber akademik, jadi keberadaannya tidak perlu diverifikasi ulang."""
    th = th or DecisionThresholds()
    status, confidence, assessed, rules = _support(support, th)
    return Decision(
        final_status=status,
        support_status=status,
        support_assessed=assessed,
        confidence=confidence,
        rules_fired=rules,
        thresholds=th,
    )


def _support(
    s: SupportSignals | None, th: DecisionThresholds
) -> tuple[Status, float | None, bool, list[str]]:
    # R4 — tidak ada teks evidence
    if s is None or s.evidence_scope == "none" or s.evidence_count == 0:
        return "insufficient_evidence", None, False, ["R4:no_evidence_text"]
    rules: list[str] = []
    # R5 — tidak relevan
    if (
        s.relevance is not None
        and s.relevance < th.tau_irrelevant
        and (s.max_retrieval_score is None or s.max_retrieval_score < th.tau_retrieval)
    ):
        return "irrelevant_citation", round(th.tau_irrelevant - s.relevance, 4), True, ["R5:irrelevant"]
    if s.entail is None or s.contradict is None:
        return "insufficient_evidence", None, False, ["R4b:nli_not_run"]
    e, c, n = s.entail, s.contradict, s.neutral or 0.0
    # R6 — keputusan dukungan
    if c >= th.tau_contra and c > e:
        status: Status = "contradictory"
        margin = c - max(e, n)
        rules.append("R6a:contradiction")
    elif e >= th.tau_entail:
        status = "supported"
        margin = e - max(c, n)
        rules.append("R6b:entailment")
    elif s.evidence_scope == "abstract":
        status = "insufficient_evidence"
        margin = None
        rules.append("R6c:abstract_only_not_entailed")
    else:
        status = "unsupported"
        margin = max(n, c) - e
        rules.append("R6d:not_entailed_fulltext")
    confidence = round(margin, 4) if margin is not None else None
    # R8 — abstain bila margin kecil
    if (
        confidence is not None
        and confidence < th.tau_abstain
        and status in ("supported", "unsupported", "contradictory")
    ):
        rules.append(f"R8:abstain(margin={confidence})")
        return "insufficient_evidence", confidence, True, rules
    return status, confidence, True, rules


_NOTICE_TEXT: dict[str, tuple[str, Literal["info", "warning", "error"]]] = {
    "retraction": ("Karya ini telah DITARIK (retraction)", "error"),
    "withdrawal": ("Karya ini telah DITARIK (withdrawal)", "error"),
    "expression_of_concern": ("Penerbit menerbitkan expression of concern untuk karya ini", "warning"),
    "correction": ("Karya ini memiliki koreksi", "info"),
    "other": ("Karya ini memiliki pemberitahuan editorial", "info"),
}
_NOTICE_SOURCE = {"retraction-watch": "Retraction Watch via Crossref", "publisher": "penerbit via Crossref"}


def notice_findings(meta: MetadataVerification) -> list[Finding]:
    """Retraksi dan pemberitahuan editorial lain. Tidak mengubah status: status menilai klaim dan metadata,
    retraksi dilaporkan di sampingnya agar penulis tidak mengutip karya yang sudah ditarik."""
    m = meta.matched
    if m is None:
        return []
    out: list[Finding] = []
    for n in m.notices:
        text, sev = _NOTICE_TEXT[n.type]
        bits = [b for b in (n.date, _NOTICE_SOURCE.get(n.source or "", n.source)) if b]
        detail = text + (f" ({'; '.join(bits)})" if bits else "") + "."
        if n.notice_doi:
            detail += f" Pemberitahuan: https://doi.org/{n.notice_doi}"
        out.append(Finding(type=f"notice_{n.type}", severity=sev, detail=detail))
    return out


def _metadata_findings(meta: MetadataVerification) -> list[Finding]:
    out: list[Finding] = []
    for i in meta.indicators:
        out.append(Finding(type=f"indicator_{i.code}", severity="warning", detail=i.detail))
    labels = {"doi": "DOI", "title": "Judul", "authors": "Penulis", "year": "Tahun", "venue": "Venue"}
    for f in meta.fields:
        if f.status in ("mismatch", "minor"):
            out.append(
                Finding(
                    type=f"metadata_{f.field}_{f.status}",
                    severity="error" if f.status == "mismatch" and f.field in ("doi", "title") else "warning",
                    detail=f"{labels.get(f.field, f.field)}: dikutip “{f.cited}”, ditemukan “{f.found}”"
                    + (f" (skor {f.score})" if f.score is not None else ""),
                )
            )
    out.extend(notice_findings(meta))
    if meta.coverage == "partial":
        failed = sorted({a.provider for a in meta.attempts if a.outcome == "error"})
        out.append(
            Finding(
                type="partial_coverage",
                severity="info",
                detail=f"Sumber gagal dihubungi: {', '.join(failed)}.",
            )
        )
    return out


def decide_similarity(
    meta: MetadataVerification,
    similarity: float | None,
    tau: float,
    evidence_scope: EvidenceScope,
    th: DecisionThresholds | None = None,
    model: str = "similarity",
) -> Decision:
    """Aturan baseline M2/M3 (docs/16): gerbang metadata R1–R3 sama dengan HCV-RAG, lalu
    similarity ≥ τ → supported, selain itu unsupported. BUKAN bagian HCV-RAG; hanya pembanding."""
    th = th or DecisionThresholds()
    gated = decide(meta, None, th)
    if gated.final_status in ("unverified", "suspected_fabricated", "invalid_metadata"):
        return gated
    if similarity is None or evidence_scope == "none":
        return gated.model_copy(update={"rules_fired": [*gated.rules_fired, "B0:no_text_for_similarity"]})
    status: Status = "supported" if similarity >= tau else "unsupported"
    return Decision(
        final_status=status,
        support_status=status,
        support_assessed=True,
        confidence=round(abs(similarity - tau), 4),
        rules_fired=[r for r in gated.rules_fired if not r.startswith("R4")]
        + [f"B1:{model}({similarity:.4f}{'>=' if status == 'supported' else '<'}{tau})"],
        findings=gated.findings,
        thresholds=th,
    )
