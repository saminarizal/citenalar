"""Unified Academic Publication Model + normalisasi identifier (docs/07, Master Prompt §19)."""

from __future__ import annotations

import html
import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_DOI_PREFIXES = ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/", "doi:")
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_NON_ALNUM_RE = re.compile(r"[^\w\s]", re.UNICODE)


def utcnow_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def normalize_doi(value: str | None) -> str | None:
    """'https://doi.org/10.1038/NATURE14539 ' → '10.1038/nature14539'. Return None bila bukan DOI."""
    if not value:
        return None
    v = value.strip()
    low = v.lower()
    for p in _DOI_PREFIXES:
        if low.startswith(p):
            v = v[len(p) :]
            break
    v = v.strip().rstrip(".").lower()
    return v if _DOI_RE.match(v) else None


def normalize_title(value: str | None) -> str:
    """Untuk pencocokan, bukan tampilan: NFKC, casefold, tanpa tanda baca/HTML, spasi tunggal."""
    if not value:
        return ""
    t = unicodedata.normalize("NFKC", html.unescape(_TAG_RE.sub(" ", value))).casefold()
    t = _NON_ALNUM_RE.sub(" ", t)
    return _WS_RE.sub(" ", t).strip()


def strip_markup(value: str | None) -> str | None:
    """Abstrak JATS/HTML → teks polos."""
    if not value:
        return None
    t = html.unescape(_TAG_RE.sub(" ", value))
    t = _WS_RE.sub(" ", t).strip()
    return t or None


def reconstruct_inverted_abstract(index: Mapping[str, Sequence[int]] | None) -> str | None:
    """OpenAlex `abstract_inverted_index` → teks."""
    if not index:
        return None
    positions: dict[int, str] = {}
    for word, idxs in index.items():
        for i in idxs:
            positions[int(i)] = word
    if not positions:
        return None
    return " ".join(positions[i] for i in sorted(positions))


class Author(BaseModel):
    name: str
    given: str | None = None
    family: str | None = None
    orcid: str | None = None


class CitationCount(BaseModel):
    """Selalu per provider + waktu; TIDAK pernah dijumlahkan lintas provider."""

    provider: str
    count: int
    retrieved_at: str


class Identifiers(BaseModel):
    doi: str | None = None
    pmid: str | None = None
    pmcid: str | None = None
    openalex: str | None = None
    s2: str | None = None
    scopus_eid: str | None = None
    arxiv: str | None = None


NoticeType = Literal["retraction", "expression_of_concern", "correction", "withdrawal", "other"]

_NOTICE_TYPES: dict[str, NoticeType] = {
    "retraction": "retraction",
    "expression_of_concern": "expression_of_concern",
    "expression-of-concern": "expression_of_concern",
    "correction": "correction",
    "erratum": "correction",
    "corrigendum": "correction",
    "withdrawal": "withdrawal",
    "removal": "withdrawal",
}


class EditorialNotice(BaseModel):
    """Pemberitahuan editorial atas sebuah karya (retraksi, expression of concern, koreksi).

    Diambil dari field `updated-by` Crossref, yang memuat data penerbit dan Retraction Watch.
    `source` mencatat asal pemberitahuan apa adanya; tidak pernah ditebak.
    """

    type: NoticeType
    label: str | None = None
    notice_doi: str | None = None
    date: str | None = None  # YYYY-MM-DD
    source: str | None = None  # "publisher" | "retraction-watch" (Crossref)
    provider: str = "crossref"


def notices_from_crossref(updated_by: Any) -> list[EditorialNotice]:
    out: list[EditorialNotice] = []
    seen: set[tuple[str, str | None]] = set()
    for u in updated_by or []:
        if not isinstance(u, Mapping):
            continue
        raw = str(u.get("type") or "").strip().lower()
        kind = _NOTICE_TYPES.get(raw, "other")
        ndoi = normalize_doi(u.get("DOI"))
        parts = ((u.get("updated") or {}).get("date-parts") or [[None]])[0]
        date = None
        if parts and parts[0]:
            date = "-".join(f"{int(x):02d}" if i else str(int(x)) for i, x in enumerate(parts[:3]))
        key = (kind, ndoi)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            EditorialNotice(
                type=kind,
                label=u.get("label") or (raw or None),
                notice_doi=ndoi,
                date=date,
                source=u.get("source"),
            )
        )
    return out


class Publication(BaseModel):
    provider: str
    provider_record_id: str | None = None
    title: str | None = None
    authors: list[Author] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    publisher: str | None = None
    issn: list[str] = Field(default_factory=list)
    document_type: str | None = None
    language: str | None = None
    abstract: str | None = None
    identifiers: Identifiers = Field(default_factory=Identifiers)
    is_open_access: bool | None = None
    oa_url: str | None = None
    citation_count: CitationCount | None = None
    source_url: str | None = None
    retrieved_at: str = Field(default_factory=utcnow_iso)
    access_note: str | None = None  # mis. "Scopus non-subscriber view"
    notices: list[EditorialNotice] = Field(default_factory=list)

    @property
    def normalized_title(self) -> str:
        return normalize_title(self.title)


class SearchQuery(BaseModel):
    """Query terstruktur. `keywords` menerima sintaks boolean (AND/OR/NOT huruf besar, "frasa",
    -kata, title:/author:, kurung); diterjemahkan per provider oleh `query_translator`."""

    keywords: str | None = Field(default=None, max_length=2000)
    title: str | None = Field(default=None, max_length=1000)
    author: str | None = Field(default=None, max_length=300)
    doi: str | None = None
    pmid: str | None = Field(default=None, pattern=r"^\d{1,9}$")
    exact_phrase: str | None = Field(default=None, max_length=500)
    exclude: list[str] = Field(default_factory=list, max_length=20)
    journal: str | None = Field(default=None, max_length=300)
    issn: str | None = Field(default=None, pattern=r"^\d{4}-?\d{3}[\dXx]$")
    year_from: int | None = Field(default=None, ge=1500, le=2100)
    year_to: int | None = Field(default=None, ge=1500, le=2100)
    max_results: int = Field(default=50, ge=1, le=1000)

    def is_empty(self) -> bool:
        return not any(
            [
                self.keywords,
                self.title,
                self.author,
                self.doi,
                self.pmid,
                self.exact_phrase,
                self.journal,
                self.issn,
            ]
        )

    def normalized_issn(self) -> str | None:
        if not self.issn:
            return None
        v = self.issn.replace("-", "").upper()
        return f"{v[:4]}-{v[4:]}"


class ProviderSearchResult(BaseModel):
    provider: str
    items: list[Publication]
    total: int | None = None  # jumlah hit menurut provider (bila tersedia)
    warnings: list[str] = Field(default_factory=list)
    translated_query: dict[str, Any] = Field(default_factory=dict)  # untuk reproducibility (tanpa secret)


def year_from_parts(parts: Any) -> int | None:
    """Crossref date-parts [[2015, 5, 27]] → 2015."""
    try:
        y = int(parts[0][0])
    except (TypeError, IndexError, ValueError):
        return None
    return y if 1500 <= y <= 2100 else None


def year_from_text(value: str | None) -> int | None:
    if not value:
        return None
    m = re.search(r"\b(1[5-9]\d\d|20\d\d|2100)\b", value)
    return int(m.group(1)) if m else None
