"""CLI pengembang & Lab: `python -m app.cli <perintah>` (vertical slice M-A, docs/20 §3).

Kredensial provider dibaca dari environment (sama dengan CI), tidak pernah dari file/argumen:
CITENALAR_CONTACT_EMAIL, OPENALEX_API_KEY, NCBI_API_KEY, S2_API_KEY, ELSEVIER_API_KEY, ELSEVIER_INSTTOKEN.
Aplikasi desktop tidak memakai jalur ini (key dari secure storage OS).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from app.academic_retrieval.registry import ProviderRegistry
from app.citation_extraction import extract
from app.decision_engine import decide
from app.document_processing import DocumentError, parse_document
from app.explainability import explain
from app.metadata_verification import MetadataVerifier, ReferenceInput

ENV_KEYS = {
    "openalex": ("OPENALEX_API_KEY", None),
    "pubmed": ("NCBI_API_KEY", None),
    "s2": ("S2_API_KEY", None),
    "scopus": ("ELSEVIER_API_KEY", "ELSEVIER_INSTTOKEN"),
    "gscholar_serpapi": ("SERPAPI_API_KEY", None),
}


def _env(name: str | None) -> str | None:
    v = os.environ.get(name or "", "").strip()
    return v or None


def registry_from_env() -> ProviderRegistry:
    reg = ProviderRegistry()
    reg.set_contact_email(_env("CITENALAR_CONTACT_EMAIL"))
    for pid, (k, t) in ENV_KEYS.items():
        key, tok = _env(k), _env(t)
        if key or tok:
            reg.set_credentials(pid, key, tok)
    return reg


def _out(obj: object) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def cmd_parse(a: argparse.Namespace) -> int:
    path = Path(a.file)
    doc = parse_document(path.read_bytes(), path.name)
    ex = extract(doc)
    if a.json:
        _out({"document": doc.model_dump(exclude={"sentences"}), "extraction": ex.model_dump()})
        return 0
    print(f"{doc.source_name}: {doc.format}, halaman={doc.pages}, kalimat={len(doc.sentences)}")
    print(f"  gaya sitasi={ex.style}")
    for w in doc.warnings + ex.warnings:
        print(f"  ! {w}")
    print("  statistik:", ", ".join(f"{k}={v}" for k, v in ex.stats.items()))
    for r in ex.references:
        authors = ", ".join(r.authors[:3])
        print(f"  [{r.id}] {r.year or '----'} {authors} — {r.title} | doi={r.doi} ({r.parse_confidence})")
    return 0


async def _verify_refs(
    refs: list[ReferenceInput], providers: list[str] | None, concurrency: int
) -> list[dict[str, object]]:
    reg = registry_from_env()
    verifier = MetadataVerifier(reg)
    sem = asyncio.Semaphore(concurrency)

    async def one(r: ReferenceInput) -> dict[str, object]:
        async with sem:
            meta = await verifier.verify(r, providers)
        d = decide(meta)
        return {
            "reference": r.model_dump(),
            "metadata": meta.model_dump(),
            "decision": d.model_dump(),
            "explanation": explain(d, meta).model_dump(),
        }

    try:
        return list(await asyncio.gather(*(one(r) for r in refs)))
    finally:
        await reg.aclose()


def cmd_verify_ref(a: argparse.Namespace) -> int:
    ref = ReferenceInput(
        raw=a.raw,
        doi=a.doi,
        title=a.title,
        authors=[x.strip() for x in (a.authors or "").split(";") if x.strip()],
        year=a.year,
        venue=a.venue,
    )
    if not any([ref.doi, ref.title, ref.raw]):
        print("Isi minimal --doi, --title, atau --raw.", file=sys.stderr)
        return 2
    res = asyncio.run(_verify_refs([ref], _providers(a), 1))[0]
    if a.json:
        _out(res)
    else:
        print(res["explanation"]["text"])  # type: ignore[index]
    return 0


def cmd_verify_doc(a: argparse.Namespace) -> int:
    path = Path(a.file)
    doc = parse_document(path.read_bytes(), path.name)
    ex = extract(doc)
    refs = ex.references[: a.limit] if a.limit else ex.references
    results = asyncio.run(
        _verify_refs([ReferenceInput.from_entry(r) for r in refs], _providers(a), a.concurrency)
    )
    if a.json:
        _out({"extraction": ex.model_dump(), "verification": results})
        return 0
    counts: Counter[str] = Counter()
    for r, res in zip(refs, results, strict=True):
        decision: dict[str, Any] = res["decision"]  # type: ignore[assignment]
        meta: dict[str, Any] = res["metadata"]  # type: ignore[assignment]
        status = str(decision["final_status"])
        counts[status] += 1
        codes = ",".join(i["code"] for i in meta["indicators"]) or "-"
        print(
            f"[{r.id}] {status:22} exist={meta['existence']:9} sev={meta['severity']:8} "
            f"ind={codes:10} {(r.title or r.raw)[:70]}"
        )
    print("ringkasan:", dict(counts))
    return 0


def _providers(a: argparse.Namespace) -> list[str] | None:
    return [p.strip() for p in a.providers.split(",") if p.strip()] if a.providers else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.cli", description="CiteNalar engine CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse", help="parse dokumen + ekstraksi sitasi")
    p.add_argument("file")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_parse)
    v = sub.add_parser("verify-ref", help="verifikasi satu referensi")
    for name in ("--doi", "--title", "--authors", "--year", "--venue", "--raw", "--providers"):
        v.add_argument(name)
    v.add_argument("--json", action="store_true")
    v.set_defaults(fn=cmd_verify_ref)
    d = sub.add_parser("verify-doc", help="parse dokumen lalu verifikasi semua referensinya (metadata)")
    d.add_argument("file")
    d.add_argument("--providers")
    d.add_argument("--limit", type=int, default=0)
    d.add_argument("--concurrency", type=int, default=3)
    d.add_argument("--json", action="store_true")
    d.set_defaults(fn=cmd_verify_doc)
    a = ap.parse_args(argv)
    try:
        return int(a.fn(a))
    except DocumentError as exc:
        print(f"Dokumen: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
