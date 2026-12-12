"""Peringkat jurnal: kuartil Scopus (CiteScore, lewat Scopus API) dan peringkat akreditasi SINTA.

Scopus: kuartil dihitung dari persentil CiteScore jurnal di subjek Scopus-nya (Serial Title API, kunci API
Elsevier pengguna): persentil 75-99 = Q1, 50-74 = Q2, 25-49 = Q3, 0-24 = Q4, memakai subjek dengan
persentil tertinggi. Ini kuartil yang ditampilkan Scopus sendiri; bisa berbeda dengan kuartil SJR
(SCImago). SCImago tidak dipakai: ekspor datanya dilarang untuk unduhan otomatis dan lamannya memblokir
klien non-peramban.

Negara jurnal (untuk memutuskan perlu tidaknya cek SINTA) diambil dari profil sumber OpenAlex berdasarkan
ISSN.

SINTA: tidak ada API resmi. Bila diizinkan pengguna, CiteNalar mencari ISSN di laman publik
sinta.kemdiktisaintek.go.id, pelan (paling banyak 3 bersamaan) dan hanya untuk jurnal Indonesia atau yang
negaranya tidak diketahui. Laman SINTA bisa menolak akses dari luar Indonesia atau berubah tampilan;
hasilnya dilaporkan sebagai "tidak bisa dicek", bukan "tidak terakreditasi".

Semua hasil disimpan sementara di disk. Kuartil dan peringkat adalah informasi tentang JURNAL, bukan
tentang kebenaran artikel atau sitasi.
"""

from __future__ import annotations

import asyncio
import html
import json
import re
import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, Field

Quartile = Literal["Q1", "Q2", "Q3", "Q4"]
_ISSN = re.compile(r"[0-9]{7}[0-9Xx]")


def normalize_issn(raw: str) -> str | None:
    s = re.sub(r"[^0-9Xx]", "", raw or "").upper()
    return s if _ISSN.fullmatch(s) else None


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


# ------------------------------------------------------------------ cache
class _JsonCache:
    def __init__(self, path: Path, ttl: dict[str, timedelta]) -> None:
        self.path = path
        self.ttl = ttl
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, Any]] | None = None

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._data is None:
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
            except ValueError:
                self._data = {}
        return self._data

    def get(self, key: str) -> dict[str, Any] | None:
        raw = self._load().get(key)
        if not raw:
            return None
        try:
            at = datetime.fromisoformat(raw["checked_at"])
        except (KeyError, ValueError):
            return None
        if at + self.ttl.get(str(raw.get("status")), timedelta(hours=1)) < datetime.now(UTC):
            return None
        return raw

    def put(self, key: str, value: dict[str, Any]) -> None:
        with self._lock:
            self._load()[key] = value
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._load(), ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)

    def size(self) -> int:
        return len(self._load())

    def clear(self) -> None:
        with self._lock:
            self._data = {}
        self.path.unlink(missing_ok=True)


# ------------------------------------------------------------------ Scopus
ScopusStatus = Literal["found", "not_found", "unavailable", "no_key"]


class ScopusSubject(BaseModel):
    code: str
    name: str | None = None
    percentile: int | None = None
    rank: int | None = None


class ScopusRank(BaseModel):
    status: ScopusStatus
    title: str | None = None
    source_id: str | None = None
    publisher: str | None = None
    quartile: Quartile | None = None
    percentile: int | None = None
    best_subject: str | None = None
    citescore: float | None = None
    citescore_year: int | None = None
    sjr: float | None = None
    sjr_year: int | None = None
    subjects: list[ScopusSubject] = Field(default_factory=list)
    scopus_url: str | None = None
    view: str | None = None
    coverage_start: int | None = None
    coverage_end: int | None = None
    # False = Scopus tidak lagi memperbarui jurnal ini (kemungkinan dihentikan). None = tidak diketahui.
    active: bool | None = None
    checked_at: str
    message: str | None = None


def expected_citescore_year(today: date | None = None) -> int:
    """Tahun CiteScore lengkap terbaru yang mestinya sudah terbit (CiteScore tahunan rilis sekitar Juni)."""
    d = today or datetime.now(UTC).date()
    return d.year - 1 if d.month >= 7 else d.year - 2


def quartile_of(percentile: int | None) -> Quartile | None:
    if percentile is None:
        return None
    return "Q1" if percentile >= 75 else "Q2" if percentile >= 50 else "Q3" if percentile >= 25 else "Q4"


def _num(x: Any) -> float | None:
    try:
        return float(str(x).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _int(x: Any) -> int | None:
    v = _num(x)
    return int(v) if v is not None else None


def _as_list(x: Any) -> list[Any]:
    return x if isinstance(x, list) else [x] if x else []


def parse_serial_title(payload: Any, view: str, today: date | None = None) -> ScopusRank:
    """Ambil metrik dari jawaban Serial Title API (JSON).

    Kuartil dari persentil CiteScore tahun lengkap terbaru."""
    entries = _as_list(((payload or {}).get("serial-metadata-response") or {}).get("entry"))
    e = entries[0] if entries else None
    if not isinstance(e, dict) or e.get("error"):
        return ScopusRank(status="not_found", checked_at=_now(), view=view)
    names = {str(a.get("@code")): a.get("$") for a in _as_list(e.get("subject-area")) if isinstance(a, dict)}
    url = next(
        (
            lk.get("@href")
            for lk in _as_list(e.get("link"))
            if isinstance(lk, dict) and lk.get("@ref") == "scopus-source"
        ),
        None,
    )
    sid = e.get("source-id")
    if not url and sid:
        url = f"https://www.scopus.com/sourceid/{sid}"
    sjr_rows = [r for r in _as_list((e.get("SJRList") or {}).get("SJR")) if isinstance(r, dict)]
    sjr_rows.sort(key=lambda r: _int(r.get("@year")) or 0)
    cs = e.get("citeScoreYearInfoList") or {}
    citescore = _num(cs.get("citeScoreCurrentMetric"))
    cs_year = _int(cs.get("citeScoreCurrentMetricYear"))
    subjects: list[ScopusSubject] = []
    years = [y for y in _as_list(cs.get("citeScoreYearInfo")) if isinstance(y, dict)]
    complete = sorted(
        (y for y in years if str(y.get("@status", "")).lower() == "complete"),
        key=lambda y: _int(y.get("@year")) or 0,
        reverse=True,
    )
    if complete:
        y = complete[0]
        info = []
        for lst in _as_list(y.get("citeScoreInformationList")):
            info += [i for i in _as_list((lst or {}).get("citeScoreInfo")) if isinstance(i, dict)]
        main = next((i for i in info if i.get("docType") == "all"), info[0] if info else None)
        if main:
            citescore = _num(main.get("citeScore")) if main.get("citeScore") is not None else citescore
            cs_year = _int(y.get("@year")) or cs_year
            for r in _as_list(main.get("citeScoreSubjectRank")):
                if isinstance(r, dict):
                    code = str(r.get("subjectCode"))
                    subjects.append(
                        ScopusSubject(
                            code=code,
                            name=names.get(code),
                            percentile=_int(r.get("percentile")),
                            rank=_int(r.get("rank")),
                        )
                    )
    best = max(
        (x for x in subjects if x.percentile is not None), key=lambda x: x.percentile or 0, default=None
    )
    cov_start, cov_end = _int(e.get("coverageStartYear")), _int(e.get("coverageEndYear"))
    # Jurnal yang dihentikan Scopus tetap ada di API dengan metrik lama. Penanda utama: CiteScore lengkap
    # terakhir lebih tua dari tahun CiteScore terbaru. Tahun akhir cakupan hanya dipakai bila CiteScore tidak
    # ada, karena kadang keliru (mis. tercatat 2005-2005 padahal CiteScore 2025 ada). Jurnal baru tanpa
    # CiteScore dan cakupan tidak ditandai.
    expected = expected_citescore_year(today)
    last = cs_year if cs_year is not None else cov_end
    active: bool | None = None if last is None else last >= expected
    message = None
    if active is False:
        message = (
            f"Scopus tidak lagi memperbarui jurnal ini (data terakhir {last}). Kemungkinan besar sudah "
            "dihentikan (discontinued) atau sedang dievaluasi ulang. Artikel sesudah cakupan terakhir "
            "tidak terindeks Scopus. Kuartil yang ditampilkan adalah kuartil lama."
        )
    return ScopusRank(
        status="found",
        title=e.get("dc:title"),
        source_id=str(sid) if sid else None,
        publisher=e.get("dc:publisher"),
        quartile=quartile_of(best.percentile) if best else None,
        percentile=best.percentile if best else None,
        best_subject=best.name if best else None,
        citescore=citescore,
        citescore_year=cs_year,
        sjr=_num(sjr_rows[-1].get("$")) if sjr_rows else None,
        sjr_year=_int(sjr_rows[-1].get("@year")) if sjr_rows else None,
        subjects=subjects,
        scopus_url=url,
        view=view,
        coverage_start=cov_start,
        coverage_end=cov_end,
        active=active,
        checked_at=_now(),
        message=message,
    )


class ScopusRankClient:
    """Metrik jurnal Scopus per ISSN lewat penyedia Scopus (kunci pengguna), dengan cache di disk."""

    TTL: ClassVar[dict[str, timedelta]] = {
        "found": timedelta(days=60),
        "not_found": timedelta(days=30),
        "unavailable": timedelta(hours=1),
    }

    def __init__(self, root: Path, provider: Any) -> None:
        self.provider = provider
        self.cache = _JsonCache(root / "scopus-cache.json", self.TTL)
        self._views = ("CITESCORE", "STANDARD")

    def configured(self) -> bool:
        return bool(self.provider is not None and getattr(self.provider.credentials, "api_key", None))

    async def lookup(self, issn: str) -> ScopusRank:
        if not self.configured():
            return ScopusRank(
                status="no_key",
                checked_at=_now(),
                message="Kuartil Scopus butuh kunci API Elsevier (menu API akademik).",
            )
        hit = self.cache.get(issn)
        if hit:
            return ScopusRank.model_validate(hit)
        from app.academic_retrieval.errors import ProviderError

        q = f"{issn[:4]}-{issn[4:]}"
        res: ScopusRank | None = None
        last: str | None = None
        for view in self._views:
            try:
                payload = await self.provider.serial_title(q, view)
            except ProviderError as exc:
                last = exc.message
                # Tampilan CITESCORE bisa butuh akses institusi: coba STANDARD (tanpa persentil/kuartil).
                if exc.http_status in (401, 403) and view != self._views[-1]:
                    continue
                if exc.http_status == 429:
                    last = "Kuota Scopus API habis atau terlalu cepat; coba lagi nanti."
                break
            res = (
                parse_serial_title(payload, view)
                if payload is not None
                else ScopusRank(status="not_found", checked_at=_now(), view=view)
            )
            if view != "CITESCORE" and res.status == "found":
                note = (
                    "Kunci API ini tidak mendapat data persentil CiteScore, jadi kuartil tidak bisa dihitung."
                )
                res.message = f"{res.message} {note}" if res.message else note
            break
        if res is None:
            res = ScopusRank(
                status="unavailable", checked_at=_now(), message=last or "Scopus API tidak bisa dihubungi."
            )
        self.cache.put(issn, res.model_dump())
        return res


# ------------------------------------------------------------------ negara (OpenAlex)
class SourceCountry(BaseModel):
    status: Literal["found", "not_found", "unavailable"]
    country: str | None = None  # ISO 3166-1 alpha-2, mis. "ID"
    name: str | None = None
    checked_at: str


class CountryClient:
    TTL: ClassVar[dict[str, timedelta]] = {
        "found": timedelta(days=90),
        "not_found": timedelta(days=30),
        "unavailable": timedelta(hours=1),
    }

    def __init__(self, root: Path, provider: Any) -> None:
        self.provider = provider
        self.cache = _JsonCache(root / "openalex-source-cache.json", self.TTL)

    async def lookup(self, issn: str) -> SourceCountry:
        hit = self.cache.get(issn)
        if hit:
            return SourceCountry.model_validate(hit)
        if self.provider is None or not getattr(self.provider.credentials, "api_key", None):
            return SourceCountry(status="unavailable", checked_at=_now())
        from app.academic_retrieval.errors import ProviderError

        try:
            d = await self.provider.source_by_issn(f"{issn[:4]}-{issn[4:]}")
        except ProviderError:
            res = SourceCountry(status="unavailable", checked_at=_now())
        else:
            res = (
                SourceCountry(
                    status="found",
                    country=d.get("country_code"),
                    name=d.get("display_name"),
                    checked_at=_now(),
                )
                if d
                else SourceCountry(status="not_found", checked_at=_now())
            )
        self.cache.put(issn, res.model_dump())
        return res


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


class JournalRankOut(BaseModel):
    key: str
    scopus: ScopusRank | None = None
    sinta: SintaResult | None = None
    country: str | None = None
    sinta_skipped: str | None = None  # alasan SINTA tidak dicek (mis. jurnal luar negeri menurut OpenAlex)


MAX_LOOKUPS_PER_REQUEST = 25


async def rank_journals(
    queries: list[JournalQuery],
    scopus: ScopusRankClient,
    countries: CountryClient,
    sinta: SintaClient | None,
    check_sinta: bool = True,
) -> list[JournalRankOut]:
    out: list[JournalRankOut] = []
    budget = MAX_LOOKUPS_PER_REQUEST

    async def one(q: JournalQuery) -> JournalRankOut:
        nonlocal budget
        res = JournalRankOut(key=q.key)
        issns = [i for i in dict.fromkeys(normalize_issn(x) for x in q.issn) if i]
        if not issns:
            res.sinta_skipped = "Tidak ada ISSN untuk dicek."
            return res
        cached = all(scopus.cache.get(i) or not scopus.configured() for i in issns[:1])
        if not cached:
            if budget <= 0:
                res.sinta_skipped = (
                    "Batas pengecekan per permintaan tercapai; dicek pada permintaan berikutnya."
                )
                return res
            budget -= 1
        # ISSN pertama yang ditemukan di Scopus menang; ISSN lain dicoba bila tidak ada.
        for i in issns:
            r = await scopus.lookup(i)
            res.scopus = r
            if r.status != "not_found":
                break
        if not check_sinta or sinta is None:
            return res
        c = await countries.lookup(issns[0])
        res.country = c.country
        if c.status == "found" and c.country and c.country.upper() != "ID":
            res.sinta_skipped = (
                f"Jurnal terbitan luar Indonesia ({c.country}) menurut OpenAlex; "
                "SINTA hanya untuk jurnal Indonesia."
            )
            return res
        for i in issns:
            r2 = await sinta.lookup(i)
            res.sinta = r2
            if r2.status == "found":
                break
        return res

    out = list(await asyncio.gather(*(one(q) for q in queries)))
    return out
