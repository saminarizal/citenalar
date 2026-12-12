"""Probe: apakah label Scopus dari fitur peringkat jurnal benar? Kunci dibaca dari env, tidak dicetak."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path

from app.academic_retrieval.metadata_normalizer import SearchQuery  # noqa: F401  (cek impor)
from app.academic_retrieval.providers.base_provider import ProviderCredentials
from app.academic_retrieval.providers.openalex_provider import OpenAlexProvider
from app.academic_retrieval.providers.scopus_provider import ScopusProvider
from app.journal_rank import CountryClient, JournalQuery, ScopusRankClient, SintaClient, rank_journals

CASES = [
    ("Nature", "0028-0836", "Scopus Q1"),
    ("IEEE Access", "2169-3536", "Scopus Q1"),
    ("Indonesian Journal of Science and Technology", "2528-1410", "Scopus (Indonesia)"),
    ("TELKOMNIKA", "1693-6930", "Scopus (Indonesia)"),
    ("Bulletin of Electrical Engineering and Informatics", "2302-9285", "Scopus (Indonesia)"),
    ("Indonesian J. Electrical Eng. & Computer Science", "2502-4752", "Scopus (Indonesia)"),
    ("Int. J. Electrical and Computer Engineering (IJECE)", "2088-8708", "Scopus (Indonesia), status?"),
    ("IAES Int. J. Artificial Intelligence", "2089-4872", "Scopus (Indonesia)"),
    ("IJACSA", "2158-107X", "Scopus"),
    ("Journal of Physics: Conference Series", "1742-6588", "Scopus (prosiding)"),
    ("J. Theoretical and Applied Information Technology", "1992-8645", "dihentikan Scopus?"),
    ("Kurdish Studies", "2051-4883", "dihentikan Scopus 2024?"),
    ("Jurnal RESTI", "2580-0760", "bukan Scopus (SINTA)"),
    ("ISSN tidak ada", "1234-5679", "tidak ada"),
]


def env(n: str) -> str | None:
    v = os.environ.get(n, "").strip()
    return v or None


async def main() -> None:
    sc = ScopusProvider()
    sc.set_credentials(ProviderCredentials(api_key=env("ELSEVIER_API_KEY"), insttoken=env("ELSEVIER_INSTTOKEN")))
    oa = OpenAlexProvider()
    oa.set_credentials(
        ProviderCredentials(api_key=env("OPENALEX_API_KEY"), contact_email=env("CITENALAR_CONTACT_EMAIL"))
    )
    print("kunci Elsevier ada:", bool(env("ELSEVIER_API_KEY")), "| insttoken ada:", bool(env("ELSEVIER_INSTTOKEN")))
    print("kunci OpenAlex ada:", bool(env("OPENALEX_API_KEY")))
    root = Path(tempfile.mkdtemp())
    client = ScopusRankClient(root, sc)
    countries = CountryClient(root, oa)
    sinta = SintaClient(root, "CiteNalar-lab (+https://citenalar.pages.dev)")

    print("\n=== 1. Data mentah Scopus (field kunci) ===")
    for name, issn, expect in CASES:
        for view in ("CITESCORE", "STANDARD"):
            try:
                p = await sc.serial_title(issn, view)
            except Exception as exc:  # noqa: BLE001
                print(f"{name} [{view}] GALAT {getattr(exc, 'http_status', '')} {str(exc)[:120]}")
                continue
            if p is None:
                print(f"{name} [{view}] 404 / tidak ada")
                break
            ents = (p.get("serial-metadata-response") or {}).get("entry") or []
            e = ents[0] if ents else {}
            keys = sorted(k for k in e if not k.startswith("@"))
            print(
                f"{name} [{view}] ({expect}) -> title={e.get('dc:title')!r} issn={e.get('prism:issn')} "
                f"eissn={e.get('prism:eIssn')} cov={e.get('coverageStartYear')}-{e.get('coverageEndYear')} "
                f"type={e.get('prism:aggregationType')} err={e.get('error')}"
            )
            if issn == "0028-0836":
                print("   field:", keys)
            break

    print("\n=== 2. Hasil fitur (rank_journals, seperti di aplikasi) ===")
    qs = [JournalQuery(key=f"issn:{i.replace('-', '')}", issn=[i], venue=n) for n, i, _ in CASES]
    out = await rank_journals(qs, client, countries, sinta, check_sinta=True)
    for (name, issn, expect), r in zip(CASES, out, strict=True):
        s = r.scopus
        lab = "-" if s is None else s.status
        if s and s.status == "found":
            lab = ("NONAKTIF " if s.active is False else "aktif ") + f"Scopus {s.quartile or '(tanpa kuartil)'} p{s.percentile} CS{s.citescore}/{s.citescore_year} SJR{s.sjr}/{s.sjr_year} [{s.view}]"
        sin = r.sinta.status + (f" S{r.sinta.grade}" if getattr(r.sinta, "grade", None) else "") if r.sinta else r.sinta_skipped
        print(f"- {name} ({issn}) harapan: {expect}\n    Scopus: {lab} {(s.message or '') if s else ''}\n    negara: {r.country}  SINTA: {sin}")

    print("\n=== 3. Ujung ke ujung: cari di OpenAlex lalu cek peringkat ===")
    try:
        res = await oa.search(SearchQuery(title="telecommunication tower maintenance", max_results=10))
        items = res.items
    except Exception as exc:  # noqa: BLE001
        items = []
        print("OpenAlex galat:", str(exc)[:150])
    qs2 = [JournalQuery(key=str(k), issn=list(getattr(p, "issn", None) or []), venue=p.venue) for k, p in enumerate(items)]
    out2 = await rank_journals(qs2, client, countries, sinta, check_sinta=True)
    for p, r in zip(items, out2, strict=True):
        s = r.scopus
        lab = (s.status + (f" {s.quartile}" if s.quartile else "") + (f" ({s.title})" if s.title else "")) if s else r.sinta_skipped
        print(f"- {p.venue!r} issn={getattr(p, 'issn', None)} -> {lab}")
    await sc.aclose()
    await oa.aclose()
    print("\nJSON:", json.dumps([r.model_dump() for r in out])[:200], "...")


asyncio.run(main())
