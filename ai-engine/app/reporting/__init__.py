"""Laporan verifikasi: JSON (lengkap), CSV (satu baris per sitasi), HTML mandiri (dapat dicetak ke PDF).

Laporan menyatakan dengan jelas: versi pipeline & model, profil ambang (provisional atau tidak),
bahwa confidence belum dikalibrasi, dan bahwa status netral (unverified/insufficient_evidence)
bukan tuduhan kesalahan.
"""

from __future__ import annotations

import csv
import html
import io
from collections import Counter
from typing import Any

from app.explainability import Lang, status_label, status_meaning
from app.pipeline.jobs import ItemResult, VerifyJob

STATUS_ORDER = [
    "supported",
    "unsupported",
    "contradictory",
    "invalid_metadata",
    "irrelevant_citation",
    "suspected_fabricated",
    "unverified",
    "insufficient_evidence",
]
# Sama dengan design-system/tokens (status.*, varian terang)
STATUS_COLOR = {
    "supported": "#0D9488",
    "unsupported": "#B45309",
    "contradictory": "#B91C1C",
    "invalid_metadata": "#C2410C",
    "irrelevant_citation": "#6D28D9",
    "suspected_fabricated": "#7F1D1D",
    "unverified": "#475569",
    "insufficient_evidence": "#475569",
}


def _row(job: VerifyJob, r: ItemResult) -> dict[str, Any]:
    claim = next(c for c in job.req.claims if c.citation_id == r.citation_id)
    row: dict[str, Any] = {
        "citation_id": r.citation_id,
        "marker": r.marker or "",
        "claim": claim.claim,
        "reference_id": r.reference_id,
        "reference": claim.reference.title or claim.reference.raw or "",
        "cited_doi": claim.reference.doi or "",
        "state": r.state,
    }
    if r.result is None:
        row["final_status"] = ""
        row["error"] = (r.error or {}).get("message", "")
        return row
    res = r.result
    m, d, s = res.metadata, res.decision, res.support
    top = res.evidence[0].chunk if res.evidence else None
    row.update(
        {
            "existence": m.existence,
            "found_title": m.matched.title if m.matched else "",
            "found_doi": m.matched.identifiers.doi if m.matched and m.matched.identifiers.doi else "",
            "metadata_severity": m.severity,
            "indicators": ";".join(i.code for i in m.indicators),
            "final_status": d.final_status,
            "secondary_status": d.secondary_status or "",
            "confidence": "" if d.confidence is None else d.confidence,
            "calibrated": d.calibrated,
            "relevance": "" if s is None or s.relevance is None else s.relevance,
            "nli_entail": "" if s is None or s.entail is None else s.entail,
            "nli_neutral": "" if s is None or s.neutral is None else s.neutral,
            "nli_contradict": "" if s is None or s.contradict is None else s.contradict,
            "evidence_scope": "" if s is None else s.evidence_scope,
            "top_evidence": top.text[:500] if top else "",
            "top_evidence_source": f"{top.source_type}:{top.source_provider or ''}" if top else "",
            "rules": " ".join(d.rules_fired),
            "explanation": res.explanation.text,
            "models": ";".join(f"{k}={v}" for k, v in res.models.items()),
            "thresholds": f"{d.thresholds.profile}{' (provisional)' if d.thresholds.provisional else ''}",
            "verified_at": m.verified_at,
            "error": "",
        }
    )
    return row


def to_json(job: VerifyJob) -> dict[str, Any]:
    return {
        "status": job.status().model_dump(),
        "config": job.req.config.model_dump(),
        "results": [r.model_dump() for r in job.ordered_results()],
        "notes": _notes(job),
    }


def to_csv(job: VerifyJob) -> str:
    rows = [_row(job, r) for r in job.ordered_results()]
    cols: list[str] = []
    for r in rows:
        cols.extend(k for k in r if k not in cols)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: _csv_safe(v) for k, v in r.items()})
    return buf.getvalue()


def _csv_safe(v: Any) -> Any:
    # Cegah formula injection saat CSV dibuka di spreadsheet
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def _notes(job: VerifyJob) -> list[str]:
    th = job.req.config.thresholds
    out = [
        f"Pipeline {job.status().pipeline_version}, metode {job.req.config.method}.",
        "Confidence belum dikalibrasi dan bukan probabilitas.",
        "Status 'Tidak terverifikasi' dan 'Bukti tidak cukup' berarti sistem abstain, bukan tuduhan kesalahan.",
        "Kemiripan semantik bukan bukti kebenaran; 'tidak ditemukan' tidak sama dengan 'palsu'.",
    ]
    if th.provisional:
        out.append(f"Profil ambang {th.profile} masih sementara (belum ditetapkan dari validation set).")
    return out


def to_html(job: VerifyJob, lang: str = "id") -> str:
    st = job.status()
    lg: Lang = "en" if lang == "en" else "id"
    counts: Counter[str] = Counter(r.result.decision.final_status for r in job.ordered_results() if r.result)
    e = html.escape
    parts = [
        "<!DOCTYPE html><html lang='" + lg + "'><head><meta charset='utf-8'>",
        f"<title>CiteNalar — {e(st.document_name or 'Laporan verifikasi')}</title>",
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;color:#0B192C;max-width:1100px}"
        "table{border-collapse:collapse;width:100%;font-size:13px}td,th{border:1px solid #CBD5E1;padding:6px;vertical-align:top}"
        "th{background:#F1F5F9;text-align:left}.s{font-weight:600;white-space:nowrap}.muted{color:#475569}"
        "blockquote{margin:4px 0;padding-left:8px;border-left:3px solid #CBD5E1}@media print{body{margin:0}}</style></head><body>",
        f"<h1>Laporan verifikasi sitasi</h1><p class='muted'>{e(st.document_name or '')} · dibuat {e(st.finished_at or st.created_at)}"
        f" · status job: {e(st.state)} · {st.done}/{st.total} sitasi</p>",
        "<h2>Ringkasan</h2><table><tr><th>Status</th><th>Jumlah</th></tr>",
    ]
    for s in STATUS_ORDER:
        if counts.get(s):
            parts.append(
                f"<tr><td class='s' style='color:{STATUS_COLOR[s]}'>{e(status_label(s, lg))}</td><td>{counts[s]}</td></tr>"
            )
    if st.errors:
        parts.append(f"<tr><td class='s'>Gagal diproses</td><td>{st.errors}</td></tr>")
    # Legenda: arti setiap status yang muncul di laporan ini, dalam bahasa sehari-hari
    shown = [s for s in STATUS_ORDER if counts.get(s)] + (["error"] if st.errors else [])
    if shown:
        parts.append(
            "</table><h2>Arti status</h2><table><tr><th>Status</th><th>Artinya</th><th>Yang perlu dilakukan</th></tr>"
        )
        for s in shown:
            m = status_meaning(s, lg)
            if m:
                label = status_label(s, lg) if s != "error" else "Gagal diproses"
                color = STATUS_COLOR.get(s, "#475569")
                parts.append(
                    f"<tr><td class='s' style='color:{color}'>{e(label)}</td><td>{e(m[0])}</td><td>{e(m[1])}</td></tr>"
                )
        parts.append(
            "<tr><td colspan='3' class='muted'>Status abstain (Tidak terverifikasi, Bukti tidak cukup) bukan tuduhan: "
            "ketiadaan data tidak dianggap bukti kesalahan. Ambang keputusan masih sementara.</td></tr>"
        )
    parts.append("</table><h2>Catatan metodologis</h2><ul>")
    parts += [f"<li>{e(n)}</li>" for n in _notes(job)]
    if st.models:
        parts.append(f"<li>Model: {e(', '.join(f'{k}={v}' for k, v in st.models.items()))}</li>")
    parts.append(
        "</ul><h2>Detail per sitasi</h2><table><tr><th>#</th><th>Klaim</th><th>Referensi</th><th>Status</th><th>Penjelasan & bukti</th></tr>"
    )
    for r in job.ordered_results():
        row = _row(job, r)
        status = row.get("final_status") or "error"
        color = STATUS_COLOR.get(status, "#475569")
        label = status_label(status, lg) if status != "error" else "Gagal diproses"
        ev = ""
        if r.result and r.result.evidence:
            top = r.result.evidence[0].chunk
            ev = f"<blockquote>{e(top.text[:600])}</blockquote><span class='muted'>{e(top.source_type)} · {e(top.doi or '')}</span>"
        parts.append(
            f"<tr><td>{e(row['marker'] or row['citation_id'])}</td><td>{e(row['claim'])}</td>"
            f"<td>{e(row['reference'])}<br><span class='muted'>{e(row.get('found_doi') or row.get('cited_doi') or '')}</span></td>"
            f"<td class='s' style='color:{color}'>{e(label)}</td>"
            f"<td>{e(row.get('explanation') or row.get('error') or '')}{ev}</td></tr>"
        )
    parts.append(
        "</table><p class='muted'>Dibuat oleh CiteNalar (lokal). Isi dokumen tidak dikirim ke layanan eksternal.</p></body></html>"
    )
    return "".join(parts)
