"""Ekstraksi sitasi in-text, entri daftar pustaka, dan pemetaannya (docs/13 §4, D11: heuristik Python).

Gaya yang dikenali:
- Numerik: [1], [1, 3], [2–5], [1-3, 7]
- Author-year parentetik: (Smith, 2020), (Smith & Doe, 2020a; Lee et al., 2019, p. 4), (Putra dkk., 2021)
- Author-year naratif: Smith (2020), Smith et al. (2020), Smith and Doe (2020)

Setiap hasil membawa status pemetaan: `mapped`, `ambiguous` (>1 kandidat), atau `unmatched`.
Semua heuristik; kualitasnya diukur di Lab, tidak diasumsikan.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, Field

from app.academic_retrieval.metadata_normalizer import normalize_doi, normalize_title
from app.document_processing import ParsedDocument

YEAR = r"(?:1[6-9]\d\d|20\d\d)"
_NUM_MARKER = re.compile(r"\[(\d{1,4}(?:\s*[-–—]\s*\d{1,4})?(?:\s*[,;]\s*\d{1,4}(?:\s*[-–—]\s*\d{1,4})?)*)\]")
_PAREN = re.compile(r"\(([^()]{3,400}?)\)")
_SURNAME = r"(?:(?:van|von|de|der|den|da|di|du|del|la|le|al|el|bin|binti)\s+)*[A-Z][\w'’\-]+"
_AUTHORS = (
    rf"{_SURNAME}(?:\s+(?:et\s+al\.?|dkk\.?|and\s+{_SURNAME}|&\s+{_SURNAME}|dan\s+{_SURNAME}))?"
    rf"(?:,\s+{_SURNAME})*(?:,?\s+(?:and|&|dan)\s+{_SURNAME})?"
)
_PAREN_ITEM = re.compile(
    rf"^(?:(?:see|e\.g\.|cf\.|lihat)\s*,?\s+)?(?P<authors>{_AUTHORS}),?\s+"
    rf"(?P<year>{YEAR}[a-z]?|n\.d\.|in press)"
    rf"(?:\s*,\s*(?:p|pp|hlm|hal)\.?\s*[\d–\-]+)?\s*$"
)
_NARRATIVE = re.compile(
    rf"(?P<authors>{_AUTHORS})\s+\((?P<year>{YEAR}[a-z]?)(?:,\s*(?:p|pp|hlm)\.?\s*[\d–\-]+)?\)"
)

CitationStyle = Literal["numeric", "author_year"]
MapStatus = Literal["mapped", "ambiguous", "unmatched"]


def fold(s: str) -> str:
    d = unicodedata.normalize("NFKD", s)
    return normalize_title("".join(c for c in d if not unicodedata.combining(c)))


def surname_key(authors_text: str) -> str:
    """'Smith et al.' / 'van der Berg & Lee' → 'berg' (kata terakhir nama belakang penulis pertama)."""
    first = re.split(r"\s+(?:et\s+al\.?|dkk\.?|and\b|dan\b|&)|,", authors_text.strip(), maxsplit=1)[0]
    toks = fold(first).split()
    return toks[-1] if toks else ""


# --------------------------------------------------------------------- models
class InTextCitation(BaseModel):
    id: str
    sentence_index: int
    marker: str
    style: CitationStyle
    numbers: list[int] = Field(default_factory=list)
    author_key: str | None = None
    year: str | None = None
    reference_ids: list[str] = Field(default_factory=list)
    map_status: MapStatus = "unmatched"
    candidates: list[str] = Field(default_factory=list)  # untuk ambiguous


class ReferenceEntry(BaseModel):
    id: str
    number: int | None = None
    raw: str
    doi: str | None = None
    url: str | None = None
    year: str | None = None
    title: str | None = None
    authors: list[str] = Field(default_factory=list)  # nama belakang
    venue: str | None = None
    parse_confidence: Literal["high", "medium", "low"] = "low"

    @property
    def first_author_key(self) -> str | None:
        return fold(self.authors[0]).split()[-1] if self.authors and fold(self.authors[0]) else None


class Claim(BaseModel):
    citation_id: str
    sentence_index: int
    text: str  # kalimat tanpa marker sitasi (hipotesis NLI)
    sentence: str
    context: str  # kalimat sebelum + kalimat + sesudah
    section: str | None
    page: int | None
    reference_ids: list[str]


class ExtractionResult(BaseModel):
    style: CitationStyle | Literal["mixed", "none"]
    citations: list[InTextCitation]
    references: list[ReferenceEntry]
    claims: list[Claim]
    stats: dict[str, int]
    warnings: list[str] = Field(default_factory=list)


# ------------------------------------------------------------ in-text markers
def _expand(spec: str) -> list[int]:
    out: list[int] = []
    for part in re.split(r"[,;]", spec):
        part = part.strip()
        m = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a <= b and b - a <= 50:
                out.extend(range(a, b + 1))
            else:
                out.append(a)
        elif part.isdigit():
            out.append(int(part))
    return out


def find_markers(sentence: str) -> list[tuple[str, CitationStyle, list[int], list[tuple[str, str]]]]:
    """Kembalikan (teks marker, gaya, nomor, [(author_key, year)]) untuk satu kalimat."""
    found: list[tuple[str, CitationStyle, list[int], list[tuple[str, str]]]] = []
    for m in _NUM_MARKER.finditer(sentence):
        nums = _expand(m.group(1))
        if nums:
            found.append((m.group(0), "numeric", nums, []))
    paren_spans: list[tuple[int, int]] = []
    for m in _PAREN.finditer(sentence):
        items: list[tuple[str, str]] = []
        for item in re.split(r";", m.group(1)):
            im = _PAREN_ITEM.match(item.strip())
            if im is None:
                items = []
                break
            items.append((surname_key(im.group("authors")), im.group("year")))
        if items:
            found.append((m.group(0), "author_year", [], items))
            paren_spans.append(m.span())
    for m in _NARRATIVE.finditer(sentence):
        if any(a <= m.start("year") < b for a, b in paren_spans):
            continue
        found.append((m.group(0), "author_year", [], [(surname_key(m.group("authors")), m.group("year"))]))
    return found


def strip_markers(sentence: str) -> str:
    s = _NUM_MARKER.sub("", sentence)

    def paren(m: re.Match[str]) -> str:
        items = [_PAREN_ITEM.match(x.strip()) for x in m.group(1).split(";")]
        return "" if all(items) else m.group(0)

    s = _PAREN.sub(paren, s)
    s = _NARRATIVE.sub(lambda m: m.group("authors"), s)
    s = " ".join(s.split())
    s = re.sub(r"\s+([.,;:!?])", r"\1", s)
    s = re.sub(r"[,;](?=[.,;:!?]|$)", "", s)
    return s.strip()


# ----------------------------------------------------------------- bibliography
_ENTRY_NUM = re.compile(r"^\s*(?:\[(\d{1,4})\]|(\d{1,4})[.)])\s+")
_APA_START = re.compile(rf"^{_SURNAME},\s+(?:[A-Z]\.\s*-?)+")
_DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)", re.IGNORECASE)
_URL = re.compile(r"https?://\S+")


def split_entries(lines: list[str]) -> list[tuple[int | None, str]]:
    """Baris mentah daftar pustaka → entri (nomor, teks)."""
    nonblank = [ln for ln in lines if ln.strip()]
    if not nonblank:
        return []
    numbered = sum(1 for ln in nonblank if _ENTRY_NUM.match(ln))
    entries: list[tuple[int | None, list[str]]] = []
    if numbered >= max(2, len(nonblank) // 6):
        for ln in nonblank:
            m = _ENTRY_NUM.match(ln)
            if m:
                entries.append((int(m.group(1) or m.group(2)), [ln[m.end() :].strip()]))
            elif entries:
                entries[-1][1].append(ln.strip())
    else:
        has_blank_sep = sum(1 for ln in lines if not ln.strip()) >= max(1, len(nonblank) // 4)
        cur: list[str] = []
        for ln in lines:
            s = ln.strip()
            if not s:
                if has_blank_sep and cur:
                    entries.append((None, cur))
                    cur = []
                continue
            starts_new = bool(_APA_START.match(s)) and bool(cur) and re.search(rf"\b{YEAR}", " ".join(cur))
            if not has_blank_sep and starts_new and cur and cur[-1].rstrip().endswith((".", ")")):
                entries.append((None, cur))
                cur = []
            cur.append(s)
        if cur:
            entries.append((None, cur))
    out: list[tuple[int | None, str]] = []
    for num, parts in entries:
        text = ""
        for p in parts:
            last = text.split()[-1] if text.split() else ""
            if text.endswith(("/", "-")) and _DOI.search(last):
                text = text + p  # DOI/URL terpotong: tanda hubung bagian dari DOI
            elif text.endswith("-") and p[:1].islower():
                text = text[:-1] + p  # pemenggalan kata
            else:
                text = f"{text} {p}".strip()
        out.append((num, " ".join(text.split())))
    return out


def _clean_doi(raw: str) -> str | None:
    m = _DOI.search(raw)
    if not m:
        return None
    return normalize_doi(m.group(1).rstrip(".,;)]}"))


def parse_entry(rid: str, number: int | None, raw: str) -> ReferenceEntry:
    e = ReferenceEntry(id=rid, number=number, raw=raw)
    e.doi = _clean_doi(raw)
    url = _URL.search(raw)
    if url and "doi.org" not in url.group(0):
        e.url = url.group(0).rstrip(".,;)")
    text = _DOI.sub("", _URL.sub("", raw))
    text = re.sub(r"\b(doi|DOI)\s*:?\s*$", "", text.strip()).strip()

    # APA: Author, A., & Author, B. (2020). Title. Venue, 1(2), 3–4.
    apa = re.search(rf"\((?P<y>{YEAR}[a-z]?|n\.d\.)\)\.?", text)
    # IEEE: A. Author and B. Author, "Title," Venue, vol. x, pp. y, 2020.
    ieee = re.search(r"[\"“](?P<t>[^\"”]{8,400}?)[,.]?[\"”]", text)
    if apa:
        e.year = apa.group("y")
        e.authors = _surnames(text[: apa.start()])
        rest = text[apa.end() :].strip()
        title, venue = _title_venue(rest)
        e.title, e.venue = title, venue
        e.parse_confidence = "high" if e.title and e.authors else "medium"
    elif ieee:
        e.title = ieee.group("t").strip().rstrip(",.")
        e.authors = _surnames(text[: ieee.start()])
        after = text[ieee.end() :].strip(" ,.")
        e.venue = re.split(r",\s*(?:vol|no|pp|p)\.|,\s*\d{4}", after)[0].strip(" ,.") or None
        ys = re.findall(rf"\b({YEAR}[a-z]?)\b", after)
        e.year = ys[-1] if ys else None
        e.parse_confidence = "high" if e.authors else "medium"
    else:
        # Vancouver/umum: Authors. Title. Venue. Year;Vol(Issue):pages.
        parts = [p.strip() for p in re.split(r"(?<=[A-Za-z0-9\)\]])\.\s+(?=[A-Z0-9])", text) if p.strip()]
        ys = re.findall(rf"\b({YEAR}[a-z]?)\b", text)
        e.year = ys[0] if ys else None
        if len(parts) >= 2:
            e.authors = _surnames(parts[0])
            e.title = parts[1].rstrip(".")
            e.venue = parts[2].split(";")[0].strip(" .") if len(parts) > 2 else None
            e.parse_confidence = "medium" if e.authors else "low"
    if e.title and len(e.title) < 6:
        e.title = None
    return e


def _title_venue(rest: str) -> tuple[str | None, str | None]:
    # judul berakhir pada ". " atau "? " pertama yang diikuti huruf besar
    m = re.search(r"[.?!]\s+(?=[A-Z])", rest)
    if not m:
        return (rest.strip(" .") or None), None
    title = rest[: m.start() + (1 if rest[m.start()] in "?!" else 0)].strip(" .")
    venue = re.split(r",\s*\d|\.\s|\s\d+\(", rest[m.end() :])[0].strip(" ,.")
    return title or None, venue or None


def _surnames(authors_text: str) -> list[str]:
    t = authors_text.strip().rstrip(",; ")
    if not t:
        return []
    # APA: "LeCun, Y., Bengio, Y., & Hinton, G."
    apa = re.findall(rf"({_SURNAME}),\s+(?:[A-Z]\.\s*-?\s*)+", t)
    # IEEE: "Y. LeCun, Y. Bengio, and G. Hinton"
    ieee = re.findall(rf"(?:[A-Z]\.\s*-?\s*)+({_SURNAME})", t)
    # Vancouver: "LeCun Y, Bengio Y, Hinton G"
    van = re.findall(rf"({_SURNAME})\s+[A-Z]{{1,3}}(?=,|\.|$|\s+and\b)", t)
    best = max((apa, ieee, van), key=len)
    if best:
        return [b.strip() for b in best]
    # "Yann LeCun and Geoffrey Hinton"
    names = [n.strip() for n in re.split(r",|\band\b|&|\bdan\b", t) if n.strip()]
    return [n.split()[-1] for n in names if n.split()][:50]


# ----------------------------------------------------------------- top level
def extract(doc: ParsedDocument) -> ExtractionResult:
    warnings: list[str] = []
    refs = [
        parse_entry(f"r{i + 1}", num, raw) for i, (num, raw) in enumerate(split_entries(doc.reference_lines))
    ]
    by_number = {r.number: r for r in refs if r.number is not None}
    by_author_year: dict[tuple[str, str], list[ReferenceEntry]] = defaultdict(list)
    for ref in refs:
        if ref.first_author_key and ref.year:
            by_author_year[(ref.first_author_key, ref.year)].append(ref)
            by_author_year[(ref.first_author_key, ref.year.rstrip("abcdefghijklmnopqrstuvwxyz"))].append(ref)

    citations: list[InTextCitation] = []
    for sent in doc.sentences:
        for marker, style, nums, keys in find_markers(sent.text):
            if style == "numeric":
                c = InTextCitation(
                    id=f"c{len(citations) + 1}",
                    sentence_index=sent.index,
                    marker=marker,
                    style=style,
                    numbers=nums,
                )
                hits: list[str] = []
                for n in nums:
                    r: ReferenceEntry | None = by_number.get(n)
                    if r is None and not by_number and 1 <= n <= len(refs):
                        r = refs[n - 1]  # daftar tidak bernomor: urutan
                    if r is not None:
                        hits.append(r.id)
                c.reference_ids = hits
                c.map_status = (
                    "mapped" if hits and len(hits) == len(nums) else ("unmatched" if not hits else "mapped")
                )
                citations.append(c)
            else:
                for key, year in keys:
                    c = InTextCitation(
                        id=f"c{len(citations) + 1}",
                        sentence_index=sent.index,
                        marker=marker,
                        style=style,
                        author_key=key,
                        year=year,
                    )
                    cands = _dedupe(by_author_year.get((key, year), []))
                    if len(cands) == 1:
                        c.reference_ids, c.map_status = [cands[0].id], "mapped"
                    elif len(cands) > 1:
                        c.map_status, c.candidates = "ambiguous", [x.id for x in cands]
                    citations.append(c)

    styles = {c.style for c in citations}
    doc_style: CitationStyle | Literal["mixed", "none"] = (
        "none" if not styles else ("mixed" if len(styles) > 1 else next(iter(styles)))
    )
    if not refs:
        warnings.append("Tidak ada entri daftar pustaka yang terbaca; sitasi tidak dapat dipetakan.")
    if doc_style == "none" and doc.sentences:
        warnings.append("Tidak ada marker sitasi yang dikenali (numerik atau author-year).")
    claims = _claims(doc, citations)
    stats = {
        "sentences": len(doc.sentences),
        "citations": len(citations),
        "mapped": sum(c.map_status == "mapped" for c in citations),
        "ambiguous": sum(c.map_status == "ambiguous" for c in citations),
        "unmatched": sum(c.map_status == "unmatched" for c in citations),
        "references": len(refs),
        "references_with_doi": sum(r.doi is not None for r in refs),
        "references_uncited": len({r.id for r in refs} - {rid for c in citations for rid in c.reference_ids}),
    }
    return ExtractionResult(
        style=doc_style, citations=citations, references=refs, claims=claims, stats=stats, warnings=warnings
    )


def _dedupe(xs: list[ReferenceEntry]) -> list[ReferenceEntry]:
    seen: set[str] = set()
    out = []
    for x in xs:
        if x.id not in seen:
            seen.add(x.id)
            out.append(x)
    return out


def _claims(doc: ParsedDocument, citations: list[InTextCitation]) -> list[Claim]:
    out: list[Claim] = []
    sents = doc.sentences
    for c in citations:
        s = sents[c.sentence_index]
        prev_s = sents[c.sentence_index - 1].text if c.sentence_index > 0 else ""
        next_s = sents[c.sentence_index + 1].text if c.sentence_index + 1 < len(sents) else ""
        out.append(
            Claim(
                citation_id=c.id,
                sentence_index=s.index,
                text=strip_markers(s.text),
                sentence=s.text,
                context=" ".join(x for x in (prev_s, s.text, next_s) if x),
                section=s.section,
                page=s.page,
                reference_ids=c.reference_ids,
            )
        )
    return out


def title_key(title: str | None) -> str:
    return normalize_title(title)


__all__ = [
    "Claim",
    "ExtractionResult",
    "InTextCitation",
    "ReferenceEntry",
    "extract",
    "find_markers",
    "normalize_doi",
    "parse_entry",
    "split_entries",
    "strip_markers",
]
