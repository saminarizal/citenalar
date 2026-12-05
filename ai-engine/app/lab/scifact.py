"""Adaptor SciFact → item Lab (DS-EXT, docs/15). Data diunduh pengguna; TIDAK disimpan di repo.

Sumber: https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz (allenai/scifact).
Lisensi data dicatat di docs/14 sebagai CC BY-NC 2.0 — periksa ulang LICENSE.md sebelum publikasi.

Pemetaan (dokumentasikan di laporan; ini adaptasi, bukan label asli CiteNalar):
- per (klaim, dokumen dikutip): SUPPORT → supported, CONTRADICT → contradictory,
  dokumen dikutip tanpa anotasi evidence → insufficient_evidence (bukti tidak ada di abstrak)
- split: claims_train → val (untuk tuning), claims_dev → test; claims_test tidak berlabel, diabaikan
- source_group = dokumen yang dikutip (pengelompokan anti-kebocoran per publikasi)
- metadata: mode support-only (`provided`) karena SciFact memakai ID S2ORC, bukan DOI
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from app.lab import LabItem

LABELS = {"SUPPORT": "supported", "CONTRADICT": "contradictory", "REFUTES": "contradictory"}


def _read(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def convert(data_dir: Path, version: str = "scifact-release-latest") -> list[LabItem]:
    corpus = {int(d["doc_id"]): d for d in _read(data_dir / "corpus.jsonl")}
    out: list[LabItem] = []
    seen: set[str] = set()
    files: list[tuple[str, Literal["val", "test"]]] = [
        ("claims_train.jsonl", "val"),
        ("claims_dev.jsonl", "test"),
    ]
    for fname, split in files:
        path = data_dir / fname
        if not path.is_file():
            continue
        for c in _read(path):
            evidence = c.get("evidence") or {}
            for doc_id in c.get("cited_doc_ids") or []:
                doc = corpus.get(int(doc_id))
                cid = f"scifact-{c['id']}-{doc_id}"
                if doc is None or cid in seen:
                    continue  # dokumen tak ada di korpus, atau doc_id tercantum ganda untuk klaim yang sama
                seen.add(cid)
                anns = evidence.get(str(doc_id)) or []
                labels = {LABELS.get(str(a.get("label")), "") for a in anns}
                labels.discard("")
                if len(labels) > 1:
                    continue  # anotasi campuran dalam satu dokumen: dilewati (jarang)
                gold = labels.pop() if labels else "insufficient_evidence"
                abstract = " ".join(str(s) for s in doc.get("abstract") or [])
                out.append(
                    LabItem(
                        citation_id=cid,
                        document_id=f"scifact-claim-{c['id']}",
                        claim_text=str(c["claim"]),
                        reference_title=str(doc.get("title") or ""),
                        abstract=abstract,
                        evidence_source_type="abstract",
                        ground_truth=gold,
                        split=split,
                        source_group=f"s2orc-{doc_id}",
                        error_origin="natural",
                        dataset_version=version,
                        license="CC BY-NC 2.0 (lihat allenai/scifact LICENSE.md)",
                    )
                )
    return out
