"""Lihat hasil asli Google Scholar via SerpApi setelah dinormalisasi (1 kuota). Kunci dari env, tidak dicetak."""

import asyncio
import os

from app.academic_retrieval.metadata_normalizer import SearchQuery
from app.academic_retrieval.providers.base_provider import ProviderCredentials
from app.academic_retrieval.providers.serpapi_scholar_provider import SerpApiScholarProvider


async def main() -> None:
    p = SerpApiScholarProvider()
    p.set_credentials(ProviderCredentials(api_key=os.environ["SERPAPI_API_KEY"]))
    c = await p.test_connection()
    print("koneksi:", c.status.value, "|", c.detail, "| paket:", c.access_level)
    q = SearchQuery(keywords='"citation hallucination" OR "fabricated references"', year_from=2023, max_results=10)
    r = await p.search(q)
    print("kueri Scholar:", r.translation.params if r.translation else None, "| total:", r.total, "| peringatan:", r.warnings)
    for i, x in enumerate(r.items, 1):
        print(f"{i:2}. {x.title!r}\n    penulis={[a.name for a in x.authors]} tahun={x.year} venue={x.venue!r} "
              f"doi={x.identifiers.doi} sitasi={x.citation_count.count if x.citation_count else None} "
              f"pdf={bool(x.oa_url)} catatan={x.access_note!r} abstrak={x.abstract}")
    c = await p.test_connection()
    print("sesudah:", c.detail)
    await p.aclose()


asyncio.run(main())
