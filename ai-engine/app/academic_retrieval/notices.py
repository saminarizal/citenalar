"""Lengkapi rekaman gabungan dengan pemberitahuan editorial (retraksi, koreksi) dari Crossref.

Rekaman yang ditemukan lewat OpenAlex, Semantic Scholar, PubMed, atau Scopus tidak membawa data retraksi.
Setelah deduplikasi, DOI-nya dicek sekaligus ke Crossref, yang memuat data penerbit dan Retraction Watch.
Gagal menghubungi Crossref tidak menggagalkan hasil: rekaman tetap `notices_checked=False`.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from app.academic_retrieval.errors import ProviderError
from app.academic_retrieval.metadata_normalizer import normalize_doi

if TYPE_CHECKING:
    from app.academic_retrieval.deduplication import UnifiedRecord
    from app.academic_retrieval.registry import ProviderRegistry

log = logging.getLogger(__name__)


async def attach_notices(
    records: list[UnifiedRecord], registry: ProviderRegistry, timeout_s: float = 15.0
) -> None:
    for r in records:
        # Rekaman yang ikut dari Crossref sudah membawa `updated-by`.
        if "crossref" in r.sources:
            r.notices_checked = True
    todo = [r for r in records if not r.notices_checked and r.identifiers.doi]
    if not todo:
        return
    cr = registry.get("crossref")
    get = getattr(cr, "get_notices", None)
    if get is None:
        return
    try:
        found = await asyncio.wait_for(get([r.identifiers.doi for r in todo]), timeout_s)
    except (ProviderError, TimeoutError) as err:
        log.warning("cek retraksi Crossref gagal: %s", err)
        return
    except Exception as err:
        log.warning("cek retraksi Crossref gagal tak terduga: %r", err)
        return
    for r in todo:
        doi = normalize_doi(r.identifiers.doi)
        if doi is not None and doi in found:
            for n in found[doi]:
                if all((n.type, n.notice_doi) != (x.type, x.notice_doi) for x in r.notices):
                    r.notices.append(n)
            r.notices_checked = True
