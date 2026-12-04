"""Impor data bibliografi eksternal (Kategori D): BibTeX, RIS, CSV (termasuk Publish or Perish),
CSL-JSON (Zotero/Mendeley). Semua konten diperlakukan sebagai data tak dipercaya.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any, Literal

import bibtexparser
import rispy
from bibtexparser.bparser import BibTexParser
from bibtexparser.customization import convert_to_unicode
from pydantic import BaseModel, Field

from app.academic_retrieval.metadata_normalizer import (
    Author,
    CitationCount,
    Identifiers,
    Publication,
    normalize_doi,
    strip_markup,
    utcnow_iso,
    year_from_text,
)

ImportFormat = Literal["bibtex", "ris", "csv", "json"]
Origin = Literal[
    "gscholar", "gscholar_profile", "pop", "scopus_export", "zotero", "mendeley", "endnote", "other"
]

MAX_BYTES = 20 * 1024 * 1024
MAX_RECORDS = 50_000


class ImportResult(BaseModel):
    format: ImportFormat
    origin: Origin
    records: list[Publication]
    errors: list[str] = Field(default_factory=list)
    skipped: int = 0


def _provider_label(origin: Origin) -> str:
    return f"import:{origin}"


def _authors_from_bibtex(value: str | None) -> list[Author]:
    if not value:
        return []
    out = []
    for raw in re.split(r"\s+and\s+", value.replace("\n", " ")):
        raw = raw.strip().strip("{}")
        if not raw:
            continue
        if "," in raw:
            family, given = (x.strip() for x in raw.split(",", 1))
            out.append(Author(name=f"{given} {family}".strip(), given=given or None, family=family or None))
        else:
            out.append(Author(name=raw))
    return out


def _authors_from_list(values: Iterable[str] | None) -> list[Author]:
    out = []
    for v in values or []:
        v = (v or "").strip()
        if not v:
            continue
        if "," in v:
            family, given = (x.strip() for x in v.split(",", 1))
            out.append(Author(name=f"{given} {family}".strip(), given=given or None, family=family or None))
        else:
            out.append(Author(name=v))
    return out


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    # Kurung kurawal BibTeX (proteksi huruf besar) dibuang untuk tampilan: "Deep {L}earning" → "Deep Learning"
    s = re.sub(r"[{}]", "", str(value)).strip()
    return strip_markup(s) if s else None


def parse_bibtex(text: str, origin: Origin) -> ImportResult:
    parser = BibTexParser(common_strings=True, ignore_nonstandard_types=False)
    parser.homogenize_fields = False
    parser.customization = convert_to_unicode  # {\"o} → ö
    db = bibtexparser.loads(text, parser=parser)
    recs = []
    for e in db.entries[:MAX_RECORDS]:
        recs.append(
            Publication(
                provider=_provider_label(origin),
                provider_record_id=e.get("ID"),
                title=_clean(e.get("title")),
                authors=_authors_from_bibtex(e.get("author")),
                year=year_from_text(e.get("year") or e.get("date")),
                venue=_clean(e.get("journal") or e.get("booktitle") or e.get("journaltitle")),
                publisher=_clean(e.get("publisher")),
                issn=[x for x in [_clean(e.get("issn"))] if x],
                document_type=e.get("ENTRYTYPE"),
                abstract=_clean(e.get("abstract")),
                identifiers=Identifiers(doi=normalize_doi(e.get("doi"))),
                source_url=_clean(e.get("url")),
            )
        )
    return ImportResult(
        format="bibtex", origin=origin, records=recs, skipped=max(0, len(db.entries) - MAX_RECORDS)
    )


def parse_ris(text: str, origin: Origin) -> ImportResult:
    entries = rispy.loads(text)
    recs = []
    for e in entries[:MAX_RECORDS]:
        title = e.get("title") or e.get("primary_title")
        venue = e.get("journal_name") or e.get("secondary_title") or e.get("alternate_title3")
        urls = e.get("urls") or []
        recs.append(
            Publication(
                provider=_provider_label(origin),
                provider_record_id=e.get("id"),
                title=_clean(title),
                authors=_authors_from_list((e.get("authors") or []) + (e.get("first_authors") or [])),
                year=year_from_text(str(e.get("year") or e.get("publication_year") or e.get("date") or "")),
                venue=_clean(venue),
                publisher=_clean(e.get("publisher")),
                issn=[x for x in [_clean(e.get("issn"))] if x],
                document_type=e.get("type_of_reference"),
                abstract=_clean(e.get("abstract")),
                identifiers=Identifiers(doi=normalize_doi(e.get("doi"))),
                source_url=urls[0] if urls else None,
            )
        )
    return ImportResult(format="ris", origin=origin, records=recs, skipped=max(0, len(entries) - MAX_RECORDS))


# Sinonim kolom (huruf kecil). Termasuk kolom ekspor Publish or Perish (Cites, Authors, Title, Year,
# Source, Publisher, ArticleURL, DOI, Abstract) dan ekspor CSV Scopus (Authors, Title, Year,
# Source title, Cited by, DOI, Link, Abstract, EID, PubMed ID, ISSN).
_COLS: Mapping[str, tuple[str, ...]] = {
    "title": ("title", "article title", "document title"),
    "authors": ("authors", "author", "author full names", "author(s)"),
    "year": ("year", "publication year", "pubyear"),
    "venue": ("source", "source title", "journal", "publication", "venue", "container-title"),
    "publisher": ("publisher",),
    "doi": ("doi",),
    "abstract": ("abstract",),
    "url": ("articleurl", "url", "link"),
    "cites": ("cites", "cited by", "citations", "times cited"),
    "issn": ("issn",),
    "eid": ("eid",),
    "pmid": ("pubmed id", "pmid"),
    "type": ("type", "document type"),
}


def _col_map(header: Iterable[str]) -> dict[str, str]:
    lowered = {h.strip().lower(): h for h in header if h}
    out: dict[str, str] = {}
    for key, names in _COLS.items():
        for n in names:
            if n in lowered:
                out[key] = lowered[n]
                break
    return out


def _split_authors(value: str | None) -> list[Author]:
    if not value:
        return []
    sep = ";" if ";" in value else ","
    return [Author(name=a.strip()) for a in value.split(sep) if a.strip()]


def parse_csv(text: str, origin: Origin) -> ImportResult:
    sample = text[:4096]
    try:
        dialect: type[csv.Dialect] | csv.Dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    cols = _col_map(reader.fieldnames or [])
    errors: list[str] = []
    if "title" not in cols:
        return ImportResult(
            format="csv",
            origin=origin,
            records=[],
            errors=["Kolom judul (Title) tidak ditemukan pada header CSV."],
        )
    recs = []
    now = utcnow_iso()
    count_provider = {"pop": "gscholar", "scopus_export": "scopus"}.get(origin, _provider_label(origin))
    skipped = 0
    for i, row in enumerate(reader):
        if i >= MAX_RECORDS:
            skipped += 1
            continue

        def g(k: str, r: Mapping[str, str | None] = row) -> str | None:
            c = cols.get(k)
            v = r.get(c) if c else None
            return v.strip() if isinstance(v, str) and v.strip() else None

        title = g("title")
        if not title:
            errors.append(f"Baris {i + 2}: judul kosong, dilewati.")
            continue
        cites = g("cites")
        recs.append(
            Publication(
                provider=_provider_label(origin),
                title=strip_markup(title),
                authors=_split_authors(g("authors")),
                year=year_from_text(g("year")),
                venue=g("venue"),
                publisher=g("publisher"),
                issn=[x for x in [g("issn")] if x],
                document_type=g("type"),
                abstract=g("abstract"),
                identifiers=Identifiers(doi=normalize_doi(g("doi")), scopus_eid=g("eid"), pmid=g("pmid")),
                citation_count=CitationCount(provider=count_provider, count=int(cites), retrieved_at=now)
                if cites and cites.isdigit()
                else None,
                source_url=g("url"),
            )
        )
    return ImportResult(format="csv", origin=origin, records=recs, errors=errors, skipped=skipped)


def parse_json(text: str, origin: Origin) -> ImportResult:
    data = json.loads(text)
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return ImportResult(
            format="json",
            origin=origin,
            records=[],
            errors=['JSON harus berupa array CSL-JSON atau objek {"items": [...]}.'],
        )
    recs = []
    for it in items[:MAX_RECORDS]:
        if not isinstance(it, dict):
            continue
        authors = []
        for a in it.get("author") or []:
            given, family = a.get("given"), a.get("family")
            name = " ".join(x for x in [given, family] if x) or a.get("literal") or ""
            if name:
                authors.append(Author(name=name, given=given, family=family))
        issued = (it.get("issued") or {}).get("date-parts") or [[None]]
        year = issued[0][0] if issued and issued[0] else None
        venue = it.get("container-title")
        recs.append(
            Publication(
                provider=_provider_label(origin),
                provider_record_id=str(it.get("id")) if it.get("id") is not None else None,
                title=_clean(it.get("title")),
                authors=authors,
                year=int(year) if isinstance(year, int | str) and str(year).isdigit() else None,
                venue=venue if isinstance(venue, str) else None,
                publisher=it.get("publisher"),
                document_type=it.get("type"),
                abstract=_clean(it.get("abstract")),
                identifiers=Identifiers(doi=normalize_doi(it.get("DOI")), pmid=it.get("PMID")),
                source_url=it.get("URL"),
            )
        )
    return ImportResult(format="json", origin=origin, records=recs, skipped=max(0, len(items) - MAX_RECORDS))


PARSERS: Mapping[ImportFormat, Callable[[str, Origin], ImportResult]] = {
    "bibtex": parse_bibtex,
    "ris": parse_ris,
    "csv": parse_csv,
    "json": parse_json,
}


def import_bibliographic(content: str, fmt: ImportFormat, origin: Origin = "other") -> ImportResult:
    if len(content.encode("utf-8", errors="ignore")) > MAX_BYTES:
        raise ValueError(f"File terlalu besar (> {MAX_BYTES // (1024 * 1024)} MB).")
    content = content.lstrip("﻿")
    try:
        return PARSERS[fmt](content, origin)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        return ImportResult(format=fmt, origin=origin, records=[], errors=[f"Gagal mem-parse {fmt}: {exc}"])
