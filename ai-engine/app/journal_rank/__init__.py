"""Peringkat jurnal: kuartil Scopus menurut SJR (SCImago) dan peringkat akreditasi SINTA.

SJR: CiteNalar tidak mengunduh data SCImago secara otomatis (robots.txt SCImago melarang pengunduhan
otomatis halaman ekspor). Pengguna menekan "Download data" di scimagojr.com lalu mengimpor CSV itu; berkas
diolah di komputer pengguna dan disimpan sebagai indeks lokal (ISSN → kuartil terbaik, SJR, kategori,
negara).

SINTA: tidak ada API resmi. Bila diizinkan pengguna, CiteNalar mencari ISSN di laman publik
sinta.kemdiktisaintek.go.id, satu jurnal per permintaan, pelan (paling banyak 3 bersamaan), dan menyimpan
hasilnya sementara (ditemukan 30 hari, tidak ditemukan 7 hari, gagal 1 jam). Laman SINTA bisa menolak akses
dari luar Indonesia atau berubah tampilan; hasilnya dilaporkan sebagai "tidak bisa dicek", bukan "tidak
terakreditasi".

Kuartil dan peringkat adalah informasi tentang JURNAL, bukan tentang kebenaran artikel atau sitasi.
"""

from __future__ import annotations

import asyncio
import csv
import html
import io
import json
import re
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

Quartile = Literal["Q1", "Q2", "Q3", "Q4"]
_ISSN = re.compile(r"[0-9]{7}[0-9Xx]")


def normalize_issn(raw: str) -> str | None:
    s = re.sub(r"[^0-9Xx]", "", raw or "").upper()
    return s if _ISSN.fullmatch(s) else None


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


# ------------------------------------------------------------------ SJR
class SjrCategory(BaseModel):
    name: str
    quartile: Quartile | None = None


class SjrEntry(BaseModel):
    title: str
    sourceid: str | None = None
    type: str | None = None
    issn: list[str] = Field(default_factory=list)
    sjr: float | None = None
    quartile: Quartile | None = None  # kuartil terbaik (SJR Best Quartile)
    categories: list[SjrCategory] = Field(default_factory=list)
    country: str | None = None
    publisher: str | None = None

    @property
    def url(self) -> str | None:
        return (
            f"https://www.scimagojr.com/journalsearch.php?q={self.sourceid}&tip=sid"
            if self.sourceid
            else None
        )


class SjrInfo(BaseModel):
    loaded: bool = False
    year: int | None = None
    count: int = 0
    imported_at: str | None = None
    source_name: str | None = None


class SjrImportError(ValueError):
    pass


def _float(s: str) -> float | None:
    s = (s or "").strip().replace(".", "").replace(",", ".") if "," in (s or "") else (s or "").strip()
    try:
        return float(s)
    except ValueError:
        return None


_CAT = re.compile(r"^(.*?)\s*\((Q[1-4])\)\s*$")


def parse_sjr_csv(data: bytes) -> tuple[list[SjrEntry], int | None]:
    """Baca CSV ekspor SCImago (pemisah `;`, desimal koma). Kolom dicari berdasarkan nama, bukan posisi."""
    text = data.decode("utf-8-sig", errors="replace")
    first = text.split("\n", 1)[0]
    delim = max((";", ",", "\t"), key=first.count)
    rows = csv.reader(io.StringIO(text), delimiter=delim)
    try:
        header = [h.strip() for h in next(rows)]
    except StopIteration as exc:
        raise SjrImportError("Berkas kosong.") from exc
    low = [h.lower() for h in header]

    def col(*names: str) -> int | None:
        for n in names:
            if n in low:
                return low.index(n)
        return None

    i_title, i_issn, i_q = col("title"), col("issn"), col("sjr best quartile")
    if i_title is None or i_issn is None or i_q is None:
        raise SjrImportError(
            "Ini bukan CSV SCImago: kolom Title, Issn, dan SJR Best Quartile tidak ditemukan. Unduh dari "
            "scimagojr.com → Journal Rankings → Download data."
        )
    i_sjr, i_cat, i_type = col("sjr"), col("categories"), col("type")
    i_src, i_country, i_pub = col("sourceid"), col("country"), col("publisher")
    year = None
    for h in header:
        m = re.search(r"total docs\.\s*\((\d{4})\)", h, re.I)
        if m:
            year = int(m.group(1))
            break
    out: list[SjrEntry] = []
    for r in rows:
        if len(r) <= max(i_title, i_issn, i_q):
            continue

        def g(i: int | None, row: list[str] = r) -> str:
            return row[i].strip() if i is not None and i < len(row) else ""

        issns = [x for x in (normalize_issn(p) for p in re.split(r"[,;\s]+", g(i_issn))) if x]
        q = g(i_q).upper()
        cats: list[SjrCategory] = []
        for part in g(i_cat).split(";"):
            part = part.strip()
            if not part:
                continue
            m = _CAT.match(part)
            cats.append(SjrCategory(name=m.group(1), quartile=m.group(2)) if m else SjrCategory(name=part))  # type: ignore[arg-type]
        out.append(
            SjrEntry(
                title=g(i_title),
                sourceid=g(i_src) or None,
                type=g(i_type) or None,
                issn=issns,
                sjr=_float(g(i_sjr)),
                quartile=q if q in ("Q1", "Q2", "Q3", "Q4") else None,  # type: ignore[arg-type]
                categories=cats,
                country=g(i_country) or None,
                publisher=g(i_pub) or None,
            )
        )
    if not out:
        raise SjrImportError("CSV SCImago tidak berisi baris jurnal.")
    return out, year


class SjrIndex:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._lock = threading.Lock()
        self._by_issn: dict[str, SjrEntry] | None = None
        self._by_title: dict[str, SjrEntry] = {}
        self._info = SjrInfo()

    @property
    def path(self) -> Path:
        return self.root / "sjr.json"

    def _load(self) -> None:
        if self._by_issn is not None:
            return
        with self._lock:
            if self._by_issn is not None:
                return
            by_issn: dict[str, SjrEntry] = {}
            by_title: dict[str, SjrEntry] = {}
            info = SjrInfo()
            if self.path.is_file():
                d = json.loads(self.path.read_text(encoding="utf-8"))
                info = SjrInfo.model_validate(d.get("info") or {})
                for raw in d.get("entries") or []:
                    e = SjrEntry.model_validate(raw)
                    for i in e.issn:
                        by_issn.setdefault(i, e)
                    by_title.setdefault(_norm_title(e.title), e)
            self._by_title, self._info, self._by_issn = by_title, info, by_issn

    def info(self) -> SjrInfo:
        self._load()
        return self._info

    def import_csv(self, data: bytes, source_name: str | None = None) -> SjrInfo:
        entries, year = parse_sjr_csv(data)
        info = SjrInfo(
            loaded=True,
            year=year,
            count=len(entries),
            imported_at=datetime.now(UTC).isoformat(timespec="seconds"),
            source_name=source_name,
        )
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        payload = {"info": info.model_dump(), "entries": [e.model_dump(exclude_none=True) for e in entries]}
        tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(self.path)
        with self._lock:
            self._by_issn = None
        self._load()
        return self.info()

    def delete(self) -> None:
        self.path.unlink(missing_ok=True)
        with self._lock:
            self._by_issn = None

    def lookup(self, issns: list[str], venue: str | None = None) -> SjrEntry | None:
        self._load()
        assert self._by_issn is not None
        for raw in issns:
            n = normalize_issn(raw)
            if n and n in self._by_issn:
                return self._by_issn[n]
        if venue and not issns:
            return self._by_title.get(_norm_title(venue))
        return None


# ------------------------------------------------------------------ SINTA
SINTA_BASE = "https://sinta.kemdiktisaintek.go.id"
SintaStatus = Literal["found", "not_found", "unavailable"]


class SintaResult(BaseModel):
    status: SintaStatus
    grade: int | None = None  # 1..6
    name: str | None = None
    profile_url: str | None = None
    search_url: str
    scopus_indexed: bool | None = None
    checked_at: str
    message: str | None = None


def sinta_search_url(query: str) -> str:
    from urllib.parse import quote

    return f"{SINTA_BASE}/journals/index?q={quote(query)}"


_TAG = re.compile(r"<[^>]+>")
_HREF = re.compile(r'href="([^"]*/journals/profile/(\d+)[^"]*)"[^>]*>(.*?)</a>', re.S | re.I)
_GRADE = re.compile(r"\bS\s?([1-6])\s+Accredited\b", re.I)
_P = re.compile(r"P-ISSN\s*:\s*([0-9Xx-]{8,9})", re.I)
_E = re.compile(r"E-ISSN\s*:\s*([0-9Xx-]{8,9})", re.I)


def parse_sinta_search(page: str, issn: str) -> tuple[SintaStatus, dict[str, Any]]:
    """Cari jurnal dengan ISSN ini di halaman hasil pencarian SINTA. Hanya kecocokan ISSN yang diterima."""
    want = normalize_issn(issn)
    if "affil-name" not in page:
        # Halaman tanpa daftar hasil: kosong (tidak ada jurnal) atau tampilan berubah.
        if (
            re.search(r"(no data|tidak ada data|not found|0\s+journals?)", page, re.I)
            or "Total Journals" in page
        ):
            return "not_found", {}
        return "unavailable", {"message": "Format laman SINTA tidak dikenali."}
    for chunk in page.split("affil-name")[1:]:
        chunk = chunk.split("affil-name", 1)[0]
        text = html.unescape(_TAG.sub(" ", chunk))
        found = {normalize_issn(m) for m in _P.findall(text) + _E.findall(text)}
        if want not in found:
            continue
        m = _HREF.search(chunk)
        g = _GRADE.search(text)
        name = html.unescape(_TAG.sub("", m.group(3))).strip() if m else None
        href = m.group(1) if m else None
        if href and href.startswith("/"):
            href = SINTA_BASE + href
        return "found", {
            "grade": int(g.group(1)) if g else None,
            "name": name or None,
            "profile_url": href,
            "scopus_indexed": "scopus-indexed" in chunk.lower() or None,
        }
    return "not_found", {}


_TTL = {"found": timedelta(days=30), "not_found": timedelta(days=7), "unavailable": timedelta(hours=1)}


class SintaClient:
    """Pencarian ISSN di laman SINTA, dengan cache di disk."""

    def __init__(self, root: Path, user_agent: str, timeout: float = 10.0) -> None:
        self.root = root
        self.user_agent = user_agent
        self.timeout = timeout
        self._sem = asyncio.Semaphore(3)
        self._lock = threading.Lock()
        self._cache: dict[str, dict[str, Any]] | None = None

    @property
    def path(self) -> Path:
        return self.root / "sinta-cache.json"

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._cache is None:
            try:
                self._cache = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
            except ValueError:
                self._cache = {}
        return self._cache

    def _save(self) -> None:
        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._load(), ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)

    def cached(self, issn: str) -> SintaResult | None:
        raw = self._load().get(issn)
        if not raw:
            return None
        r = SintaResult.model_validate(raw)
        if datetime.fromisoformat(r.checked_at) + _TTL[r.status] < datetime.now(UTC):
            return None
        return r

    def cache_size(self) -> int:
        return len(self._load())

    def clear(self) -> None:
        with self._lock:
            self._cache = {}
        self.path.unlink(missing_ok=True)

    async def lookup(self, issn: str, client: Any = None) -> SintaResult:
        n = normalize_issn(issn)
        url = sinta_search_url(issn)
        if n is None:
            return SintaResult(
                status="not_found", search_url=url, checked_at=_now(), message="ISSN tidak valid."
            )
        hit = self.cached(n)
        if hit:
            return hit
        import httpx

        q = f"{n[:4]}-{n[4:]}"
        url = sinta_search_url(q)
        async with self._sem:
            try:
                own = client is None
                c = client or httpx.AsyncClient(
                    timeout=self.timeout, headers={"User-Agent": self.user_agent}, follow_redirects=True
                )
                try:
                    r = await c.get(url)
                finally:
                    if own:
                        await c.aclose()
            except httpx.HTTPError as exc:
                res = SintaResult(
                    status="unavailable",
                    search_url=url,
                    checked_at=_now(),
                    message=f"SINTA tidak bisa dihubungi ({exc}).",
                )
                self._remember(n, res)
                return res
        if r.status_code != 200:
            msg = (
                "SINTA menolak akses (HTTP 403). Biasanya terjadi bila diakses dari luar Indonesia "
                "atau lewat VPN."
                if r.status_code == 403
                else f"SINTA menjawab HTTP {r.status_code}."
            )
            res = SintaResult(status="unavailable", search_url=url, checked_at=_now(), message=msg)
        else:
            status, data = parse_sinta_search(r.text, n)
            res = SintaResult(status=status, search_url=url, checked_at=_now(), **data)
        self._remember(n, res)
        return res

    def _remember(self, issn: str, res: SintaResult) -> None:
        self._load()[issn] = res.model_dump()
        self._save()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# ------------------------------------------------------------------ gabungan
class JournalQuery(BaseModel):
    key: str
    issn: list[str] = Field(default_factory=list)
    venue: str | None = None


class SjrOut(BaseModel):
    title: str
    quartile: Quartile | None
    sjr: float | None
    year: int | None
    categories: list[SjrCategory]
    country: str | None
    url: str | None


class JournalRankOut(BaseModel):
    key: str
    sjr: SjrOut | None = None
    sinta: SintaResult | None = None
    sinta_skipped: str | None = None  # alasan SINTA tidak dicek (mis. jurnal luar negeri menurut SJR)


MAX_SINTA_PER_REQUEST = 25


async def rank_journals(
    queries: list[JournalQuery], sjr: SjrIndex, sinta: SintaClient | None, check_sinta: bool = True
) -> list[JournalRankOut]:
    info = sjr.info()
    out: list[JournalRankOut] = []
    todo: list[tuple[JournalRankOut, str]] = []
    for q in queries:
        e = sjr.lookup(q.issn, q.venue) if info.loaded else None
        res = JournalRankOut(
            key=q.key,
            sjr=SjrOut(
                title=e.title,
                quartile=e.quartile,
                sjr=e.sjr,
                year=info.year,
                categories=e.categories,
                country=e.country,
                url=e.url,
            )
            if e
            else None,
        )
        out.append(res)
        issns = [i for i in (normalize_issn(x) for x in q.issn) if i]
        if not check_sinta or sinta is None:
            continue
        if not issns:
            res.sinta_skipped = "Tidak ada ISSN untuk dicek di SINTA."
            continue
        if e is not None and e.country and e.country.lower() != "indonesia":
            res.sinta_skipped = (
                f"Jurnal terbitan {e.country} menurut SCImago; SINTA hanya untuk jurnal Indonesia."
            )
            continue
        cached = next((c for c in (sinta.cached(i) for i in issns) if c and c.status == "found"), None)
        if cached:
            res.sinta = cached
            continue
        todo.append((res, issns[0]))
    if sinta is not None:
        import httpx

        batch, rest = todo[:MAX_SINTA_PER_REQUEST], todo[MAX_SINTA_PER_REQUEST:]
        async with httpx.AsyncClient(
            timeout=sinta.timeout, headers={"User-Agent": sinta.user_agent}, follow_redirects=True
        ) as client:
            results = await asyncio.gather(*(sinta.lookup(i, client) for _, i in batch))
        for (res, _), r in zip(batch, results, strict=True):
            res.sinta = r
        for res, _ in rest:
            res.sinta_skipped = (
                "Batas pengecekan SINTA per permintaan tercapai; dicek pada permintaan berikutnya."
            )
    return out
