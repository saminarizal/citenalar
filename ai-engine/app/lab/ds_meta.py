"""DS-META (docs/15 §1, §3 langkah 6): referensi nyata dari Crossref + perturbasi sintetis terkontrol.

Tiga langkah, masing-masing menghasilkan berkas yang dapat dibekukan dan di-hash:

1. `fetch_crossref_sample` — sampel acak karya nyata (metadata Crossref, CC0). Sampel Crossref tidak
   dapat di-seed, jadi berkas hasilnya **dibekukan** (dicatat tanggal ambil) dan dipakai ulang.
2. `build` — dari berkas seed: satu item `valid` per karya, satu perturbasi per karya (jenis bergilir),
   dan referensi `fabricated` sintetis. Deterministik untuk seed RNG yang sama. Semua item hasil
   perturbasi/fabrikasi diberi `error_origin="synthetic"` (dilaporkan terpisah, docs/15 §6).
3. `meta_metrics` — metrik subtugas metadata/fabrikasi (RQ1, RQ5): deteksi per jenis kesalahan,
   false positive pada referensi valid, coverage — terpisah dari macro-F1 8 status.

Batasan yang harus dilaporkan: perturbasi sintetis tidak mewakili seluruh pola kesalahan alami;
referensi fiktif disusun dari potongan judul/nama nyata sehingga realistis tetapi tidak menggambarkan
pola generasi LLM tertentu.
"""

from __future__ import annotations

import hashlib
import random
import re
import string
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from app.academic_retrieval.metadata_normalizer import normalize_doi
from app.lab import LabItem, Prediction
from app.metadata_verification import title_similarity

DATASET_VERSION = "ds-meta-0.1.0"
NO_CLAIM = "(item metadata — tanpa klaim; hanya untuk M1/subtugas metadata)"
LICENSE = "Metadata Crossref (CC0) + perturbasi sintetis CiteNalar"
CROSSREF_WORKS = "https://api.crossref.org/works"

MetaLabel = Literal[
    "valid",
    "incorrect_title",
    "incorrect_author",
    "incorrect_year",
    "incorrect_venue",
    "invalid_doi",
    "fabricated",
]
PERTURBATIONS: list[MetaLabel] = [
    "incorrect_title",
    "incorrect_author",
    "incorrect_year",
    "incorrect_venue",
    "invalid_doi",
]
FIELD_OF: dict[str, str] = {
    "incorrect_title": "title",
    "incorrect_author": "authors",
    "incorrect_year": "year",
    "incorrect_venue": "venue",
    "invalid_doi": "doi",
}
# Pemetaan ke 8 status produk (guideline DS-META §2). Kesalahan metadata apa pun → invalid_metadata;
# keputusan produk untuk tidak menaikkan kesalahan ringan menjadi INVALID_METADATA akan terlihat
# sebagai galat dan dapat di-tune (invalid_metadata_min_severity) pada split val.
STATUS_OF: dict[str, str] = {
    "valid": "supported",
    "fabricated": "suspected_fabricated",
    **{p: "invalid_metadata" for p in PERTURBATIONS},
}


@dataclass(frozen=True)
class Ref:
    title: str
    authors: tuple[str, ...]
    year: int
    venue: str
    doi: str | None


class SeedWork(BaseModel):
    doi: str
    title: str
    authors: list[str]
    year: int
    venue: str
    type: str
    source: str = "crossref"
    fetched_at: str


# ------------------------------------------------------------------- fetch
def _seed_from_crossref(m: dict[str, Any], fetched_at: str) -> SeedWork | None:
    doi = normalize_doi(m.get("DOI"))
    title = " ".join((m.get("title") or [""])[0].split())
    venue = " ".join((m.get("container-title") or [""])[0].split())
    parts = ((m.get("issued") or {}).get("date-parts") or [[None]])[0]
    year = parts[0] if parts else None
    authors = []
    for a in m.get("author") or []:
        fam = (a.get("family") or "").strip()
        if not fam:
            continue  # penulis korporat / tanpa nama keluarga tidak dipakai
        given = (a.get("given") or "").strip()
        authors.append(f"{given} {fam}".strip())
    if not (doi and len(title) >= 20 and venue and isinstance(year, int) and authors):
        return None
    if re.search(r"<[a-z]", title):  # judul dengan markup JATS: dilewati agar perbandingan adil
        return None
    return SeedWork(
        doi=doi,
        title=title,
        authors=authors[:12],
        year=year,
        venue=venue,
        type=m.get("type") or "",
        fetched_at=fetched_at,
    )


def fetch_crossref_sample(
    n: int,
    *,
    from_year: int = 2000,
    until_year: int = 2024,
    mailto: str | None = None,
    client: httpx.Client | None = None,
    max_calls: int = 30,
) -> list[SeedWork]:
    """Ambil ≥n karya jurnal nyata secara acak (`sample`, maks 100 per panggilan)."""
    fetched_at = datetime.now(UTC).isoformat(timespec="seconds")
    headers = {"User-Agent": f"CiteNalar-Lab/0.1 (mailto:{mailto})" if mailto else "CiteNalar-Lab/0.1"}
    params: dict[str, str | int] = {
        "sample": 100,
        "filter": f"type:journal-article,from-pub-date:{from_year}-01-01,until-pub-date:{until_year}-12-31",
        "select": "DOI,title,author,issued,container-title,type",
    }
    if mailto:
        params["mailto"] = mailto
    own = client is None
    c = client or httpx.Client(timeout=60, headers=headers)
    seen: dict[str, SeedWork] = {}
    try:
        for _ in range(max_calls):
            r = c.get(CROSSREF_WORKS, params=params)
            r.raise_for_status()
            for m in r.json()["message"]["items"]:
                s = _seed_from_crossref(m, fetched_at)
                if s and s.doi not in seen:
                    seen[s.doi] = s
            if len(seen) >= n:
                break
    finally:
        if own:
            c.close()
    return sorted(seen.values(), key=lambda s: s.doi)[:n]


def doi_resolves(doi: str, client: httpx.Client) -> bool | None:
    """True/False bila Crossref menjawab jelas; None bila tidak pasti (galat jaringan/5xx)."""
    try:
        r = client.get(f"{CROSSREF_WORKS}/{doi}")
    except httpx.HTTPError:
        return None
    if r.status_code == 200:
        return True
    if r.status_code == 404:
        return False
    return None


# ------------------------------------------------------------------- build
_ALNUM = string.ascii_lowercase + string.digits
_WORD = re.compile(r"[A-Za-z][A-Za-z\-]+")


def _split_of(doi: str) -> Literal["val", "test"]:
    return "val" if int(hashlib.sha256(doi.encode()).hexdigest(), 16) % 2 == 0 else "test"


def _surname(name: str) -> str:
    return name.split()[-1].lower() if name.split() else ""


def _raw(authors: list[str], year: int | str, title: str, venue: str, doi: str | None) -> str:
    names = ", ".join(authors[:3]) + (", et al." if len(authors) > 3 else "")
    out = f"{names} ({year}). {title}. {venue}."
    return out + (f" https://doi.org/{doi}" if doi else "")


def _perturb_title(title: str, donor: str, rng: random.Random) -> str | None:
    words = title.split()
    content = [k for k, w in enumerate(words) if len(w) > 3 and _WORD.fullmatch(w.strip(".,:;()"))]
    pool = [w for w in donor.split() if len(w) > 3 and _WORD.fullmatch(w.strip(".,:;()"))]
    if len(content) < 2 or not pool:
        return None
    for _ in range(20):
        new = list(words)
        for k in rng.sample(content, max(2, len(content) // 2)):
            new[k] = rng.choice(pool)
        cand = " ".join(new)
        # jelas salah (di bawah ambang 'minor'), tetapi masih terkait (bukan judul lain sama sekali)
        if 0.35 <= title_similarity(title, cand) < 0.80:
            return cand
    return None


def _perturb_doi(doi: str, rng: random.Random) -> str:
    prefix, _, suffix = doi.partition("/")
    chars = list(suffix)
    idx = [k for k, ch in enumerate(chars) if ch.isalnum()]
    for k in idx[-2:]:
        pool = string.digits if chars[k].isdigit() else string.ascii_lowercase
        chars[k] = rng.choice([x for x in pool if x != chars[k].lower()])
    return f"{prefix}/{''.join(chars)}"


class BuildReport(BaseModel):
    version: str = DATASET_VERSION
    seed: int
    seeds: int
    items: int
    by_label: dict[str, int]
    by_split: dict[str, int]
    skipped: dict[str, int]
    doi_checked: bool
    built_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


def build(
    seeds: list[SeedWork],
    seed: int = 13,
    fabricated_every: int = 5,
    check_client: httpx.Client | None = None,
) -> tuple[list[LabItem], BuildReport]:
    """Bangun item DS-META. Bila `check_client` diberikan, DOI rekaan/terperturbasi dipastikan tidak
    terdaftar di Crossref (dicoba ulang ≤5×); tanpa itu, status resolusi dicatat sebagai tidak dicek."""
    rng = random.Random(seed)
    seeds = sorted(seeds, key=lambda s: s.doi)
    items: list[LabItem] = []
    skipped: Counter[str] = Counter()
    prefixes = sorted({s.doi.split("/")[0] for s in seeds})
    surnames = sorted({a.split()[-1] for s in seeds for a in s.authors if a.split()})
    givens = sorted({a.split()[0] for s in seeds for a in s.authors if len(a.split()) > 1})

    def item(
        idx: int,
        label: MetaLabel,
        s: SeedWork,
        r: Ref,
        perturbation: dict[str, Any] | None,
        group: str,
        split: Literal["val", "test"],
    ) -> LabItem:
        return LabItem.model_validate(
            {
                "citation_id": f"dsmeta-{idx:04d}-{label}",
                "document_id": None,
                "claim_text": NO_CLAIM,
                "reference_raw": _raw(list(r.authors), r.year, r.title, r.venue, r.doi),
                "reference_title": r.title,
                "authors": list(r.authors),
                "publication_year": r.year,
                "doi": r.doi,
                "venue": r.venue,
                "ground_truth": STATUS_OF[label],
                "split": split,
                "source_group": group,
                "error_origin": "natural" if label == "valid" else "synthetic",
                "dataset_version": DATASET_VERSION,
                "license": LICENSE,
                "meta_label": label,
                "metadata_error_fields": [FIELD_OF[label]] if label in FIELD_OF else [],
                "perturbation": perturbation,
                "seed_doi": s.doi,
            }
        )

    def fresh_doi(make: Any) -> tuple[str, bool | None]:
        cand = make()
        if check_client is None:
            return cand, None
        for _ in range(5):
            res = doi_resolves(cand, check_client)
            if res is False:
                return cand, False
            cand = make()
        return cand, None

    for k, s in enumerate(seeds):
        split = _split_of(s.doi)
        group = f"work:{s.doi}"
        orig = Ref(s.title, tuple(s.authors), s.year, s.venue, s.doi)
        items.append(item(len(items), "valid", s, orig, None, group, split))

        kind = PERTURBATIONS[k % len(PERTURBATIONS)]
        others = [o for o in seeds if o.doi != s.doi]
        p: dict[str, Any] = {"field": FIELD_OF[kind]}
        bad: Ref | None = None
        if kind == "incorrect_year":
            shift = rng.choice([-6, -5, -4, -3, -2, 2, 3, 4, 5, 6])
            if s.year + shift > 2025:
                shift = -abs(shift)
            bad = replace(orig, year=s.year + shift)
            p |= {"original": s.year, "new": bad.year}
        elif kind == "incorrect_author":
            own = {_surname(x) for x in s.authors}
            donor = rng.choice([a for o in others for a in o.authors if _surname(a) not in own])
            bad = replace(orig, authors=(donor, *s.authors[1:]))
            p |= {"original": s.authors[0], "new": donor}
        elif kind == "incorrect_venue":
            venue = rng.choice([o.venue for o in others if title_similarity(o.venue, s.venue) < 0.5])
            bad = replace(orig, venue=venue)
            p |= {"original": s.venue, "new": venue}
        elif kind == "incorrect_title":
            t = _perturb_title(s.title, rng.choice(others).title, rng)
            if t is None:
                skipped["incorrect_title"] += 1
            else:
                bad = replace(orig, title=t)
                p |= {"original": s.title, "new": t}
        else:  # invalid_doi
            d, res = fresh_doi(lambda s=s: _perturb_doi(s.doi, rng))
            bad = replace(orig, doi=d)
            p |= {"original": s.doi, "new": d, "resolves_in_crossref": res}
        if bad is not None:
            items.append(item(len(items), kind, s, bad, p, group, split))

        if (k + 1) % fabricated_every == 0:
            b = rng.choice(others)
            ta, tb = s.title.split(), b.title.split()
            title = " ".join(ta[: max(2, len(ta) // 2)] + tb[len(tb) // 2 :])
            if max(title_similarity(title, o.title) for o in seeds) >= 0.75:
                skipped["fabricated_too_close"] += 1
                continue
            authors = tuple(f"{rng.choice(givens)} {rng.choice(surnames)}" for _ in range(rng.randint(1, 4)))
            fake = Ref(title, authors, rng.randint(2005, 2024), rng.choice(seeds).venue, None)
            resolves: bool | None = None
            if rng.random() < 0.7:
                doi, resolves = fresh_doi(
                    lambda: f"{rng.choice(prefixes)}/{''.join(rng.choices(_ALNUM, k=8))}"
                )
                fake = replace(fake, doi=doi)
            meta = {"title_from": [s.doi, b.doi], "resolves_in_crossref": resolves}
            items.append(item(len(items), "fabricated", s, fake, meta, group, split))
    by_label = Counter(str((i.model_extra or {})["meta_label"]) for i in items)
    report = BuildReport(
        seed=seed,
        seeds=len(seeds),
        items=len(items),
        by_label=dict(sorted(by_label.items())),
        by_split=dict(Counter(i.split for i in items)),
        skipped=dict(skipped),
        doi_checked=check_client is not None,
    )
    return items, report


# ----------------------------------------------------------------- metrics
def error_cases(items: list[LabItem], preds: list[Prediction], limit: int = 50) -> list[dict[str, Any]]:
    """Kasus untuk analisis galat: item valid yang ditandai dan item rusak/fiktif yang lolos.
    Berisi nilai metadata mentah — hanya cetak/unggah untuk sumber CC0 (docs/15 §6)."""
    by = {i.citation_id: i for i in items}
    out: list[dict[str, Any]] = []
    for p in preds:
        i = by.get(p.citation_id)
        label = str((i.model_extra or {}).get("meta_label")) if i else None
        if label is None or label == "None":
            continue
        bad_valid = label == "valid" and p.pred != "supported"
        missed = label != "valid" and p.pred == "supported"
        if not (bad_valid or missed):
            continue
        out.append(
            {
                "citation_id": p.citation_id,
                "meta_label": label,
                "pred": p.pred,
                "existence": p.metadata.existence,
                "match_method": p.metadata.match_method,
                "indicators": [x.code for x in p.metadata.indicators],
                "fields": [
                    {"field": f.field, "status": f.status, "cited": f.cited, "found": f.found}
                    for f in p.metadata.fields
                    if f.status not in ("match",)
                ],
                "attempts": [f"{a.provider}:{a.operation}:{a.outcome}" for a in p.metadata.attempts],
            }
        )
        if len(out) >= limit:
            break
    return out


class LabelMetrics(BaseModel):
    n: int
    status: dict[str, int]
    flagged_rate: float  # status ≠ supported (produk menandai masalah apa pun)
    target_rate: float  # status = status target (invalid_metadata / suspected_fabricated / supported)
    field_detected_strict: float | None = None  # field yang diubah berstatus mismatch
    field_detected_lenient: float | None = None  # mismatch atau minor
    existence: dict[str, int]


class MetaMetrics(BaseModel):
    n: int
    coverage: float  # existence ≠ unknown
    valid_false_positive_rate: float | None  # item valid yang ditandai masalah
    valid_any_field_mismatch_rate: float | None
    fabricated_detection_rate: float | None  # fabricated → suspected_fabricated
    fabricated_wrongly_found_rate: float | None  # fabricated dicocokkan ke karya nyata
    by_label: dict[str, LabelMetrics]


def _rate(x: int, n: int) -> float:
    return round(x / n, 4) if n else 0.0


def meta_metrics(items: list[LabItem], preds: list[Prediction]) -> MetaMetrics:
    labels = {i.citation_id: str((i.model_extra or {}).get("meta_label")) for i in items}
    groups: dict[str, list[Prediction]] = defaultdict(list)
    for p in preds:
        if labels.get(p.citation_id) not in (None, "None"):
            groups[labels[p.citation_id]].append(p)
    out: dict[str, LabelMetrics] = {}
    for label, ps in sorted(groups.items()):
        n = len(ps)
        fs = FIELD_OF.get(label)
        strict = lenient = None
        if fs:

            def hit(p: Prediction, ok: tuple[str, ...], fs: str = fs, label: str = label) -> bool:
                if label == "invalid_doi" and any(i.code in ("I1", "I2") for i in p.metadata.indicators):
                    return True
                return any(f.field == fs and f.status in ok for f in p.metadata.fields)

            strict = _rate(sum(hit(p, ("mismatch",)) for p in ps), n)
            lenient = _rate(sum(hit(p, ("mismatch", "minor")) for p in ps), n)
        out[label] = LabelMetrics(
            n=n,
            status=dict(Counter(p.pred for p in ps)),
            flagged_rate=_rate(sum(p.pred != "supported" for p in ps), n),
            target_rate=_rate(sum(p.pred == STATUS_OF[label] for p in ps), n),
            field_detected_strict=strict,
            field_detected_lenient=lenient,
            existence=dict(Counter(p.metadata.existence for p in ps)),
        )
    valid = groups.get("valid", [])
    fab = groups.get("fabricated", [])
    return MetaMetrics(
        n=len(preds),
        coverage=_rate(sum(p.metadata.existence != "unknown" for p in preds), len(preds)),
        valid_false_positive_rate=_rate(sum(p.pred != "supported" for p in valid), len(valid))
        if valid
        else None,
        valid_any_field_mismatch_rate=_rate(
            sum(any(f.status == "mismatch" for f in p.metadata.fields) for p in valid), len(valid)
        )
        if valid
        else None,
        fabricated_detection_rate=_rate(sum(p.pred == "suspected_fabricated" for p in fab), len(fab))
        if fab
        else None,
        fabricated_wrongly_found_rate=_rate(sum(p.metadata.existence == "found" for p in fab), len(fab))
        if fab
        else None,
        by_label=out,
    )
