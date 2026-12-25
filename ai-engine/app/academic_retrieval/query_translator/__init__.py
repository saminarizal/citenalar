"""Query AST + translator per provider (docs/13 §3, FR-SRCH-04/05).

Satu query pengguna → AST → sintaks asli tiap provider. Setiap degradasi semantik (operator
yang tidak didukung, field yang dicari sebagai kata kunci, filter yang diterapkan setelah
pengambilan) dicatat di `warnings`; tidak ada parameter yang dibuang diam-diam.

Sintaks `keywords`:
- kata dipisah spasi = AND;  `AND`, `OR`, `NOT` (huruf besar) dan kurung
- `"frasa eksak"`;  `-kata` atau `-"frasa"` = NOT
- `title:kata`, `title:"frasa"`, `author:"nama"` (alias `ti:`, `au:`)

Sumber sintaks provider (dicek 2026-12-05): OpenAlex `search` mendukung AND/OR/NOT huruf besar
dan frasa; Semantic Scholar `/paper/search` hanya teks polos, kata bertanda hubung tidak
menghasilkan apa pun (diganti spasi); Crossref tanpa boolean; PubMed dan Scopus boolean penuh.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.academic_retrieval.metadata_normalizer import (
    Publication,
    SearchQuery,
    normalize_doi,
    normalize_title,
)

FieldName = Literal["any", "title", "author"]
Mode = Literal["search", "doi", "pmid"]


# ---------------------------------------------------------------------------- AST
@dataclass(frozen=True)
class Term:
    text: str
    exact: bool = False
    field: FieldName = "any"


@dataclass(frozen=True)
class And:
    items: tuple[Node, ...]


@dataclass(frozen=True)
class Or:
    items: tuple[Node, ...]


@dataclass(frozen=True)
class Not:
    item: Node


Node = Term | And | Or | Not


class QuerySyntaxError(ValueError):
    """Query tidak dapat diparse; pesan ditampilkan apa adanya ke pengguna."""


class TranslationUnsupported(Exception):
    """Provider tidak dapat mengekspresikan query ini sama sekali."""


_FIELD_ALIASES: dict[str, FieldName] = {"title": "title", "ti": "title", "author": "author", "au": "author"}
_TOKEN_RE = re.compile(
    r"""\s*(?:
        (?P<lp>\() | (?P<rp>\)) |
        (?P<field>(?:title|ti|author|au)):(?=\S) |
        (?P<neg>-)(?=["\w(]) |
        "(?P<phrase>[^"]*)(?P<close>"?) |
        (?P<word>[^\s()"]+)
    )""",
    re.VERBOSE | re.IGNORECASE,
)


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if m is None or m.end() == pos:
            if text[pos:].strip() == "":
                break
            raise QuerySyntaxError(f"Karakter tidak dikenali di posisi {pos + 1}.")
        pos = m.end()
        if m.group("lp"):
            tokens.append(("lp", "("))
        elif m.group("rp"):
            tokens.append(("rp", ")"))
        elif m.group("field"):
            tokens.append(("field", m.group("field").lower()))
        elif m.group("neg"):
            tokens.append(("neg", "-"))
        elif m.group("phrase") is not None:
            if not m.group("close"):
                raise QuerySyntaxError("Tanda kutip frasa tidak ditutup.")
            phrase = " ".join(m.group("phrase").split())
            if phrase:
                tokens.append(("phrase", phrase))
        elif m.group("word"):
            w = m.group("word")
            tokens.append(("op", w) if w in ("AND", "OR", "NOT") else ("word", w))
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self.t = tokens
        self.i = 0

    def peek(self) -> tuple[str, str] | None:
        return self.t[self.i] if self.i < len(self.t) else None

    def take(self) -> tuple[str, str]:
        tok = self.t[self.i]
        self.i += 1
        return tok

    def parse(self) -> Node | None:
        if not self.t:
            return None
        node = self.or_expr()
        if self.peek() is not None:
            kind, val = self.peek()  # type: ignore[misc]
            raise QuerySyntaxError("Kurung tutup berlebih." if kind == "rp" else f"Token tak terduga: {val}")
        return node

    def or_expr(self) -> Node:
        items = [self.and_expr()]
        while self.peek() == ("op", "OR"):
            self.take()
            items.append(self.and_expr())
        return _flat(Or, items)

    def and_expr(self) -> Node:
        items = [self.unary()]
        while True:
            nxt = self.peek()
            if nxt is None or nxt[0] == "rp" or nxt == ("op", "OR"):
                break
            if nxt == ("op", "AND"):
                self.take()
            items.append(self.unary())
        return _flat(And, items)

    def unary(self) -> Node:
        nxt = self.peek()
        if nxt is None:
            raise QuerySyntaxError("Query berakhir setelah operator.")
        if nxt in (("op", "NOT"), ("neg", "-")):
            self.take()
            return Not(self.unary())
        return self.atom()

    def atom(self) -> Node:
        kind, val = self.take()
        if kind == "lp":
            if self.peek() is None or self.peek() == ("rp", ")"):
                raise QuerySyntaxError("Kurung kosong atau tidak ditutup.")
            node = self.or_expr()
            if self.peek() != ("rp", ")"):
                raise QuerySyntaxError("Kurung tidak ditutup.")
            self.take()
            return node
        if kind == "field":
            if self.peek() is None or self.peek()[0] not in ("word", "phrase"):  # type: ignore[index]
                raise QuerySyntaxError(f"'{val}:' harus diikuti kata atau frasa.")
            k2, v2 = self.take()
            return Term(v2, exact=k2 == "phrase", field=_FIELD_ALIASES[val])
        if kind == "word":
            return Term(val)
        if kind == "phrase":
            return Term(val, exact=True)
        raise QuerySyntaxError(f"Operator '{val}' tidak pada tempatnya.")


def _flat(kind: type[And] | type[Or], items: list[Node]) -> Node:
    out: list[Node] = []
    for it in items:
        out.extend(it.items if isinstance(it, kind) else [it])
    return out[0] if len(out) == 1 else kind(tuple(out))


def parse_boolean(text: str | None) -> Node | None:
    """String query → AST (None bila kosong)."""
    if not text or not text.strip():
        return None
    return _Parser(_tokenize(text)).parse()


def build_ast(q: SearchQuery) -> Node | None:
    parts: list[Node] = []
    kw = parse_boolean(q.keywords)
    if kw is not None:
        parts.append(kw)
    if q.exact_phrase and q.exact_phrase.strip():
        parts.append(Term(" ".join(q.exact_phrase.split()), exact=True))
    if q.title and q.title.strip():
        parts.append(Term(" ".join(q.title.split()), exact=True, field="title"))
    if q.author and q.author.strip():
        parts.append(Term(" ".join(q.author.split()), exact=True, field="author"))
    for ex in q.exclude:
        ex = " ".join(ex.split()).strip('"')
        if ex:
            parts.append(Not(Term(ex, exact=" " in ex)))
    if not parts:
        return None
    return _flat(And, parts)


def split_top(node: Node | None) -> tuple[list[Node], list[Node]]:
    """Pisahkan anak AND tingkat atas menjadi (positif, negatif)."""
    if node is None:
        return [], []
    items = list(node.items) if isinstance(node, And) else [node]
    pos: list[Node] = [n for n in items if not isinstance(n, Not)]
    neg: list[Node] = [n.item for n in items if isinstance(n, Not)]
    return pos, neg


def leaves(node: Node) -> list[Term]:
    if isinstance(node, Term):
        return [node]
    if isinstance(node, Not):
        return leaves(node.item)
    return [t for it in node.items for t in leaves(it)]


def contains(node: Node, kind: type[And] | type[Or] | type[Not]) -> bool:
    if isinstance(node, kind):
        return True
    if isinstance(node, Not):
        return contains(node.item, kind)
    if isinstance(node, (And, Or)):
        return any(contains(it, kind) for it in node.items)
    return False


def validate(q: SearchQuery) -> Node | None:
    """Raise QuerySyntaxError bila query tidak punya kriteria positif sama sekali."""
    if q.doi:
        if normalize_doi(q.doi) is None:
            raise QuerySyntaxError("DOI tidak valid (format 10.xxxx/…).")
        return None
    if q.pmid:
        return None
    ast = build_ast(q)
    pos, _ = split_top(ast)
    if not pos and not (q.issn or q.journal):
        raise QuerySyntaxError("Query harus memuat minimal satu kriteria positif (bukan hanya pengecualian).")
    if q.year_from and q.year_to and q.year_from > q.year_to:
        raise QuerySyntaxError("Tahun awal lebih besar dari tahun akhir.")
    return ast


# ------------------------------------------------------------------ post-filter
def _norm(s: str) -> str:
    return f" {normalize_title(s)} "


def matches(node: Node, text: str) -> bool:
    """Evaluasi boolean AST terhadap teks (judul + abstrak) yang sudah dinormalisasi."""
    if isinstance(node, Term):
        needle = normalize_title(node.text)
        return bool(needle) and f" {needle} " in text
    if isinstance(node, Not):
        return not matches(node.item, text)
    if isinstance(node, And):
        return all(matches(it, text) for it in node.items)
    return any(matches(it, text) for it in node.items)


@dataclass
class PostFilters:
    """Filter yang tidak bisa diekspresikan ke provider, diterapkan setelah pengambilan."""

    exclude: list[Node] = field(default_factory=list)
    venue_contains: str | None = None
    issn: str | None = None

    def active(self) -> bool:
        return bool(self.exclude or self.venue_contains or self.issn)

    def to_dict(self) -> dict[str, Any]:
        return {
            "exclude": [render_generic(n) for n in self.exclude],
            "venue_contains": self.venue_contains,
            "issn": self.issn,
        }


def apply_post_filters(items: list[Publication], pf: PostFilters) -> tuple[list[Publication], list[str]]:
    if not pf.active():
        return items, []
    kept: list[Publication] = []
    dropped_exclude = dropped_venue = dropped_issn = no_abstract = 0
    venue_norm = normalize_title(pf.venue_contains) if pf.venue_contains else None
    for p in items:
        if pf.exclude:
            if not p.abstract:
                no_abstract += 1
            text = _norm(f"{p.title or ''} {p.abstract or ''}")
            if any(matches(n, text) for n in pf.exclude):
                dropped_exclude += 1
                continue
        if venue_norm and venue_norm not in normalize_title(p.venue):
            dropped_venue += 1
            continue
        if pf.issn and pf.issn not in {i.upper() for i in p.issn}:
            dropped_issn += 1
            continue
        kept.append(p)
    notes: list[str] = []
    if pf.exclude:
        msg = f"Pengecualian (NOT) diterapkan setelah pengambilan: {dropped_exclude} hasil dibuang."
        if no_abstract:
            msg += f" {no_abstract} hasil tanpa abstrak hanya diperiksa judulnya."
        notes.append(msg)
    if venue_norm:
        notes.append(f"Filter nama jurnal diterapkan setelah pengambilan: {dropped_venue} hasil dibuang.")
    if pf.issn:
        notes.append(
            f"Filter ISSN diterapkan setelah pengambilan: {dropped_issn} hasil dibuang "
            "(termasuk yang tidak mencantumkan ISSN)."
        )
    return kept, notes


# ------------------------------------------------------------------ translation
@dataclass
class Translation:
    provider: str
    supported: bool = True
    mode: Mode = "search"
    params: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    post_filters: PostFilters = field(default_factory=PostFilters)
    author_lookup: list[str] = field(default_factory=list)
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "supported": self.supported,
            "mode": self.mode,
            "native": self.params,
            "warnings": self.warnings,
            "post_filters": self.post_filters.to_dict() if self.post_filters.active() else None,
            "author_lookup": self.author_lookup or None,
            "reason": self.reason,
        }


def render_generic(node: Node) -> str:
    """Bentuk kanonik (untuk log/riwayat & tampilan)."""
    if isinstance(node, Term):
        body = f'"{node.text}"' if node.exact else node.text
        return body if node.field == "any" else f"{node.field}:{body}"
    if isinstance(node, Not):
        return f"NOT {_paren(node.item, render_generic)}"
    op = " AND " if isinstance(node, And) else " OR "
    return op.join(_paren(it, render_generic) for it in node.items)


def _paren(node: Node, fn: Any) -> str:
    s: str = fn(node)
    return f"({s})" if isinstance(node, (And, Or)) else s


def _has_other_criteria(q: SearchQuery) -> bool:
    return any(
        [q.keywords, q.title, q.author, q.exact_phrase, q.exclude, q.journal, q.issn, q.year_from, q.year_to]
    )


def translate(provider: str, q: SearchQuery) -> Translation:
    """Terjemahkan query untuk satu provider. QuerySyntaxError untuk input tidak valid."""
    ast = validate(q)
    t = Translation(provider=provider)
    if (q.doi or q.pmid) and provider in KEYWORD_ID_PROVIDERS:
        # Google Scholar tidak punya lookup identifier: DOI/PMID dicari sebagai teks.
        t.mode, t.params = "search", {"q": f'"{normalize_doi(q.doi) or q.doi}"' if q.doi else str(q.pmid)}
        t.warnings.append("Google Scholar tidak punya lookup DOI/PMID; identifier dicari sebagai kata kunci.")
        if _has_other_criteria(q):
            t.warnings.append("Pencarian berdasarkan identifier: kriteria lain diabaikan.")
        return t
    if q.doi or q.pmid:
        if q.doi:
            t.mode, t.params = "doi", {"doi": normalize_doi(q.doi)}
        else:
            if provider == "crossref":
                return _unsupported(t, "Crossref tidak mengindeks PMID; gunakan DOI.")
            t.mode, t.params = "pmid", {"pmid": q.pmid}
        if _has_other_criteria(q):
            t.warnings.append("Pencarian berdasarkan identifier: kriteria lain diabaikan.")
        return t
    renderer = _RENDERERS.get(provider)
    if renderer is None:
        return _unsupported(t, f"Provider '{provider}' tidak mendukung pencarian otomatis.")
    try:
        renderer(t, q, ast)
    except TranslationUnsupported as exc:
        return _unsupported(t, str(exc))
    return t


def _unsupported(t: Translation, reason: str) -> Translation:
    t.supported = False
    t.reason = reason
    t.params = {}
    return t


# --- PubMed & Scopus: boolean penuh, NOT biner ---------------------------------------------
def _boolean_render(node: Node, term_fn: Any, not_op: str) -> str:
    if isinstance(node, Term):
        return str(term_fn(node))
    if isinstance(node, Not):
        raise TranslationUnsupported("NOT tanpa operand positif di dalam grup tidak dapat diterjemahkan.")
    if isinstance(node, Or):
        if any(isinstance(it, Not) for it in node.items):
            raise TranslationUnsupported("'OR NOT …' tidak dapat diterjemahkan ke sintaks provider ini.")
        return " OR ".join(_wrap(it, term_fn, not_op) for it in node.items)
    pos = [it for it in node.items if not isinstance(it, Not)]
    neg = [it.item for it in node.items if isinstance(it, Not)]
    if not pos:
        raise TranslationUnsupported("Grup AND hanya berisi NOT.")
    s = " AND ".join(_wrap(it, term_fn, not_op) for it in pos)
    for n in neg:
        s += f" {not_op} {_wrap(n, term_fn, not_op)}"
    return s


def _wrap(node: Node, term_fn: Any, not_op: str) -> str:
    s = _boolean_render(node, term_fn, not_op)
    return f"({s})" if isinstance(node, (And, Or)) else s


def _chain(pos: list[Node], neg: list[Node], filters: list[str], term_fn: Any, not_op: str) -> str:
    parts = [_wrap(n, term_fn, not_op) for n in pos] + filters
    if not parts:
        raise TranslationUnsupported("Tidak ada kriteria positif yang dapat dikirim.")
    s = " AND ".join(parts)
    for n in neg:
        s += f" {not_op} {_wrap(n, term_fn, not_op)}"
    return s


_PM_UNSAFE = re.compile(r'["\[\]]')


def _pm_term(t: Term) -> str:
    text = _PM_UNSAFE.sub(" ", t.text).strip()
    quoted = f'"{text}"' if (t.exact or " " in text) else text
    tag = {"any": "", "title": "[ti]", "author": "[au]"}[t.field]
    return f"{quoted}{tag}"


def _render_pubmed(t: Translation, q: SearchQuery, ast: Node | None) -> None:
    pos, neg = split_top(ast)
    filters: list[str] = []
    if q.journal:
        filters.append(f'"{_PM_UNSAFE.sub(" ", q.journal).strip()}"[ta]')
    if q.issn:
        filters.append(f'"{q.normalized_issn()}"[ta]')
    if q.year_from or q.year_to:
        filters.append(f"{q.year_from or 1800}:{q.year_to or 3000}[dp]")
    t.params = {"term": _chain(pos, neg, filters, _pm_term, "NOT")}


_SC_UNSAFE = re.compile(r'[(){}"\\]')


def _sc_term(t: Term) -> str:
    text = _SC_UNSAFE.sub(" ", t.text).strip()
    if t.field == "author":
        return f"AUTH({text})"
    code = "TITLE" if t.field == "title" else "TITLE-ABS-KEY"
    return f'{code}("{text}")' if (t.exact or " " in text) else f"{code}({text})"


def _render_scopus(t: Translation, q: SearchQuery, ast: Node | None) -> None:
    pos, neg = split_top(ast)
    filters: list[str] = []
    if q.journal:
        filters.append(f'SRCTITLE("{_SC_UNSAFE.sub(" ", q.journal).strip()}")')
    if q.issn:
        filters.append(f"ISSN({q.normalized_issn()})")
    if q.year_from:
        filters.append(f"PUBYEAR > {q.year_from - 1}")
    if q.year_to:
        filters.append(f"PUBYEAR < {q.year_to + 1}")
    t.params = {"query": _chain(pos, neg, filters, _sc_term, "AND NOT"), "view": "STANDARD"}


# --- OpenAlex: boolean di `search`, field title/author lewat filter -------------------------
def _oa_text(node: Node) -> str:
    if isinstance(node, Term):
        text = node.text.replace('"', " ").strip()
        return f'"{text}"' if node.exact and node.field == "any" else text
    if isinstance(node, Not):
        raise TranslationUnsupported("NOT di dalam grup OR tidak didukung OpenAlex.")
    if isinstance(node, Or):
        return " OR ".join(_oa_wrap(it) for it in node.items)
    pos = [it for it in node.items if not isinstance(it, Not)]
    neg = [it.item for it in node.items if isinstance(it, Not)]
    s = " AND ".join(_oa_wrap(it) for it in pos)
    for n in neg:
        s += f" NOT {_oa_wrap(n)}"
    return s


def _oa_wrap(node: Node) -> str:
    s = _oa_text(node)
    return f"({s})" if isinstance(node, (And, Or)) else s


def _render_openalex(t: Translation, q: SearchQuery, ast: Node | None) -> None:
    pos, neg = split_top(ast)
    filters: list[str] = []
    text_pos: list[Node] = []
    for n in pos:
        if isinstance(n, Term) and n.field == "title":
            filters.append(f"title.search:{n.text.replace(',', ' ')}")
        elif isinstance(n, Term) and n.field == "author":
            t.author_lookup.append(n.text)
        else:
            if any(lf.field != "any" for lf in leaves(n)):
                t.warnings.append(
                    "OpenAlex: field title:/author: di dalam OR dicari sebagai kata kunci biasa."
                )
            text_pos.append(n)
    if text_pos:
        simple = all(isinstance(n, Term) for n in text_pos) and not neg
        if simple:
            t.params["search"] = " ".join(_oa_text(n) for n in text_pos)
        else:
            s = " AND ".join(_oa_wrap(n) for n in text_pos)
            for n in neg:
                s += f" NOT {_oa_wrap(n)}"
            t.params["search"] = s
    elif neg:
        t.post_filters.exclude.extend(neg)
        t.warnings.append(
            "OpenAlex: NOT tanpa kata kunci positif tidak dapat dikirim; diterapkan setelah pengambilan."
        )
    if q.issn:
        filters.append(f"primary_location.source.issn:{q.normalized_issn()}")
    if q.journal:
        t.post_filters.venue_contains = q.journal
        t.warnings.append(
            "OpenAlex: filter nama jurnal tidak tersedia; disaring berdasarkan nama venue setelah "
            "pengambilan (gunakan ISSN untuk hasil tepat)."
        )
    if q.year_from or q.year_to:
        filters.append(f"publication_year:{q.year_from or 1500}-{q.year_to or 2100}")
    if filters:
        t.params["filter"] = ",".join(filters)


# --- Crossref & Semantic Scholar: tanpa boolean -------------------------------------------
def _positive_terms(pos: list[Node]) -> list[Term]:
    out: list[Term] = []
    for n in pos:
        if isinstance(n, Not):
            continue
        if isinstance(n, Term):
            out.append(n)
        else:
            out.extend(_positive_terms(list(n.items)))
    return out


def _degrade_notes(t: Translation, name: str, pos: list[Node], neg: list[Node]) -> None:
    if any(contains(n, Or) for n in pos):
        t.warnings.append(
            f"{name} tidak mendukung OR; semua kata digabung menjadi satu query relevansi "
            "(hasil diurutkan menurut skor, bukan disaring secara boolean)."
        )
    inner_not = [n.item for p in pos for n in _nots(p)]
    if neg or inner_not:
        t.post_filters.exclude.extend(neg + inner_not)
        t.warnings.append(
            f"{name} tidak mendukung NOT; pengecualian diterapkan setelah pengambilan (judul/abstrak)."
        )


def _nots(node: Node) -> list[Not]:
    if isinstance(node, Not):
        return [node]
    if isinstance(node, Term):
        return []
    return [n for it in node.items for n in _nots(it)]


def _render_crossref(t: Translation, q: SearchQuery, ast: Node | None) -> None:
    pos, neg = split_top(ast)
    _degrade_notes(t, "Crossref", pos, neg)
    terms = _positive_terms(pos)
    top_authors = [n.text for n in pos if isinstance(n, Term) and n.field == "author"]
    bib = [x.text for x in terms if x not in [n for n in pos if isinstance(n, Term) and n.field == "author"]]
    if any(x.exact and " " in x.text and x.field == "any" for x in terms):
        t.warnings.append("Crossref tidak mendukung frasa eksak; kata-kata frasa dicari tanpa urutan.")
    if any(x.field == "title" for x in terms) and any(x.field == "any" for x in terms):
        t.warnings.append(
            "Crossref tidak memisahkan judul dan kata kunci; keduanya digabung dalam query.bibliographic."
        )
    params: dict[str, Any] = {}
    if bib:
        params["query.bibliographic"] = " ".join(bib)
    if top_authors:
        params["query.author"] = " ".join(top_authors)
    if q.journal:
        params["query.container-title"] = q.journal
        t.post_filters.venue_contains = q.journal
        t.warnings.append(
            "Crossref: nama jurnal hanya memengaruhi skor; disaring berdasarkan nama venue setelah "
            "pengambilan (gunakan ISSN untuk hasil tepat)."
        )
    if bib or top_authors or q.journal:
        # Dengan cursor paging, Crossref TIDAK mengurutkan berdasarkan relevansi kecuali
        # sort=score diminta eksplisit (diverifikasi live 2026-12-05).
        params["sort"] = "score"
        params["order"] = "desc"
    filters: list[str] = []
    if q.year_from:
        filters.append(f"from-pub-date:{q.year_from}")
    if q.year_to:
        filters.append(f"until-pub-date:{q.year_to}")
    if q.issn:
        filters.append(f"issn:{q.normalized_issn()}")
    if filters:
        params["filter"] = ",".join(filters)
    t.params = params


def _render_s2(t: Translation, q: SearchQuery, ast: Node | None) -> None:
    pos, neg = split_top(ast)
    _degrade_notes(t, "Semantic Scholar", pos, neg)
    terms = _positive_terms(pos)
    if not terms:
        raise TranslationUnsupported("Semantic Scholar /paper/search memerlukan kata kunci.")
    if any(x.field == "author" for x in terms):
        t.warnings.append(
            "Semantic Scholar /paper/search tidak memiliki filter penulis; nama penulis ikut "
            "sebagai kata kunci (gunakan Author Profile Search untuk pencarian penulis)."
        )
    if any(x.field == "title" for x in terms):
        t.warnings.append("Judul dicari sebagai kata kunci (tanpa pencocokan field judul).")
    if any(x.exact and " " in x.text for x in terms if x.field == "any"):
        t.warnings.append(
            "Semantic Scholar tidak mendukung frasa eksak; kata-kata frasa dicari tanpa urutan."
        )
    text = " ".join(x.text for x in terms)
    if "-" in text:
        text = text.replace("-", " ")
        t.warnings.append(
            "Tanda hubung diganti spasi (kata bertanda hubung tidak menghasilkan apa pun di S2)."
        )
    params: dict[str, Any] = {"query": " ".join(text.replace('"', " ").split())}
    if q.year_from or q.year_to:
        params["year"] = f"{q.year_from or ''}-{q.year_to or ''}"
    if q.journal:
        params["venue"] = q.journal.replace(",", " ")
    if q.issn:
        t.post_filters.issn = q.normalized_issn()
        t.warnings.append("Semantic Scholar tidak punya filter ISSN; disaring setelah pengambilan.")
    t.params = params


_GS_UNSAFE = re.compile(r'["()]')


def _gs_term(t: Term) -> str:
    text = _GS_UNSAFE.sub(" ", t.text).strip()
    text = " ".join(text.split())
    if t.field == "author":
        return f'author:"{text}"'
    body = f'"{text}"' if (t.exact or (t.field == "title" and " " in text)) else text
    return f"intitle:{body}" if t.field == "title" else body


def _gs_render(node: Node) -> str:
    """Sintaks Google Scholar: spasi = AND, OR (huruf besar), -istilah untuk pengecualian."""
    if isinstance(node, Term):
        return _gs_term(node)
    if isinstance(node, Not):
        inner = node.item
        if not isinstance(inner, Term):
            raise TranslationUnsupported("Google Scholar hanya mendukung NOT untuk satu istilah (-kata).")
        return f"-{_gs_term(inner)}"
    if isinstance(node, Or):
        if any(isinstance(it, Not) for it in node.items):
            raise TranslationUnsupported("'OR NOT …' tidak dapat diterjemahkan ke Google Scholar.")
        if any(not isinstance(it, Term) for it in node.items):
            raise TranslationUnsupported("Google Scholar tidak mendukung kurung di dalam OR.")
        return " OR ".join(_gs_term(it) for it in node.items)  # type: ignore[arg-type]
    return " ".join(_gs_render(it) for it in node.items)


def _render_gscholar(t: Translation, q: SearchQuery, ast: Node | None) -> None:
    parts: list[str] = []
    if ast is not None:
        pos, neg = split_top(ast)
        if not pos and not q.journal:
            raise TranslationUnsupported("Google Scholar memerlukan minimal satu kata kunci positif.")
        if any(isinstance(n, Or) for n in pos) and len(pos) > 1:
            t.warnings.append(
                "Google Scholar tidak mendukung kurung; OR berlaku pada istilah di kiri-kanannya saja."
            )
        parts.extend(_gs_render(n) for n in pos)
        parts.extend(_gs_render(Not(n)) if not isinstance(n, Not) else _gs_render(n) for n in neg)
    if q.journal:
        parts.append(f'source:"{_GS_UNSAFE.sub(" ", q.journal).strip()}"')
    if not parts:
        raise TranslationUnsupported("Google Scholar memerlukan kata kunci, judul, penulis, atau jurnal.")
    params: dict[str, Any] = {"q": " ".join(parts)}
    if q.year_from:
        params["as_ylo"] = q.year_from
    if q.year_to:
        params["as_yhi"] = q.year_to
    if q.issn:
        t.post_filters.issn = q.normalized_issn()
        t.warnings.append(
            "Google Scholar tidak punya filter ISSN dan hasilnya tidak memuat ISSN; filter ISSN akan "
            "membuang semua hasil. Gunakan nama jurnal."
        )
    t.params = params


_RENDERERS: dict[str, Any] = {
    "pubmed": _render_pubmed,
    "scopus": _render_scopus,
    "openalex": _render_openalex,
    "crossref": _render_crossref,
    "s2": _render_s2,
    "gscholar_serpapi": _render_gscholar,
}
KEYWORD_ID_PROVIDERS = frozenset({"gscholar_serpapi"})

SEARCHABLE_PROVIDERS = tuple(_RENDERERS)
