"""DS-META builder + metrik metadata. Seed di sini SINTETIS (judul/nama karangan) — hanya menguji mekanika."""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from pathlib import Path

import httpx
import pytest

from app.academic_retrieval.metadata_normalizer import Author, Identifiers, Publication
from app.decision_engine import DecisionThresholds
from app.lab import __main__ as lab_cli
from app.lab import build_snapshot, load_items, run_items, tune, validate_items
from app.lab.ds_meta import (
    PERTURBATIONS,
    SeedWork,
    _seed_from_crossref,
    build,
    error_cases,
    fetch_crossref_sample,
    meta_metrics,
)
from app.metadata_verification import title_similarity
from app.pipeline import PipelineConfig

from .test_pipeline import FakeModels
from .test_verification import Fake, verifier

T = "2026-12-05T00:00:00+00:00"
TITLES = [
    "Adaptive sampling strategies for coastal sediment transport models",
    "Thermal tolerance of freshwater invertebrates under seasonal warming",
    "Graph-based scheduling of irrigation networks in arid farmland",
    "Measuring reading fluency gains among primary school learners",
    "Corrosion behaviour of welded aluminium joints in marine atmospheres",
    "Household energy demand responses to dynamic electricity tariffs",
    "Bayesian calibration of rainfall runoff parameters for small catchments",
    "Microbial community shifts in composting of agricultural residues",
    "Labour market outcomes of vocational graduates in emerging economies",
    "Vibration damping of composite panels with embedded viscoelastic layers",
    "Spatial patterns of urban heat islands derived from satellite imagery",
    "Peer feedback and writing quality in undergraduate engineering courses",
]
VENUES = [
    "Journal of Coastal Processes",
    "Freshwater Ecology Letters",
    "Agricultural Water Systems",
    "Reading and Literacy Review",
    "Materials and Marine Engineering",
    "Energy Policy Studies",
    "Hydrology Methods",
    "Waste Biotechnology",
    "Education and Work",
    "Composite Structures Research",
    "Remote Sensing of Cities",
    "Engineering Education Quarterly",
]
GIVEN = ["Ana", "Budi", "Chen", "Dewi", "Erik", "Fatima", "Gita", "Hiro", "Irina", "Joko", "Kemal", "Lina"]
FAMILY = [
    "Santos",
    "Wibowo",
    "Zhang",
    "Lestari",
    "Larsen",
    "Haddad",
    "Putri",
    "Tanaka",
    "Volkova",
    "Susilo",
    "Yilmaz",
    "Moreau",
]


def seeds() -> list[SeedWork]:
    return [
        SeedWork(
            doi=f"10.5555/synthetic.{k:03d}",
            title=t,
            authors=[f"{GIVEN[k]} {FAMILY[k]}", f"{GIVEN[(k + 3) % 12]} {FAMILY[(k + 5) % 12]}"],
            year=2010 + k,
            venue=VENUES[k],
            type="journal-article",
            fetched_at=T,
        )
        for k, t in enumerate(TITLES)
    ]


def pub(s: SeedWork) -> Publication:
    return Publication(
        provider="x",
        title=s.title,
        year=s.year,
        venue=s.venue,
        authors=[Author(name=a) for a in s.authors],
        identifiers=Identifiers(doi=s.doi),
        retrieved_at=T,
    )


def test_seed_from_crossref_filters_incomplete_records() -> None:
    ok = {
        "DOI": "10.1234/ABC",
        "title": ["A sufficiently long title for a seed record"],
        "container-title": ["Some Journal"],
        "issued": {"date-parts": [[2019, 3]]},
        "author": [{"given": "Ana", "family": "Santos"}, {"name": "Consortium"}],
        "type": "journal-article",
    }
    s = _seed_from_crossref(ok, T)
    assert s is not None and s.doi == "10.1234/abc" and s.authors == ["Ana Santos"] and s.year == 2019
    assert _seed_from_crossref({**ok, "author": [{"name": "Consortium"}]}, T) is None
    assert _seed_from_crossref({**ok, "container-title": []}, T) is None
    assert _seed_from_crossref({**ok, "title": ["Short"]}, T) is None
    assert _seed_from_crossref({**ok, "title": ["Effects of <i>E. coli</i> on long things"]}, T) is None


def test_fetch_sample_dedups_and_stops() -> None:
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        assert req.url.params["sample"] == "100" and "type:journal-article" in req.url.params["filter"]
        items = [
            {
                "DOI": f"10.1234/{k}",
                "title": [f"Synthetic seed title number {k} for testing"],
                "container-title": ["J"],
                "issued": {"date-parts": [[2015]]},
                "author": [{"given": "A", "family": "B"}],
            }
            for k in range(3)
        ]
        return httpx.Response(200, json={"message": {"items": items}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        got = fetch_crossref_sample(3, client=c)
    assert [s.doi for s in got] == ["10.1234/0", "10.1234/1", "10.1234/2"] and len(calls) == 1


def test_build_is_deterministic_grouped_and_labelled() -> None:
    a, rep = build(seeds(), seed=7, fabricated_every=3)
    b, _ = build(seeds(), seed=7, fabricated_every=3)
    assert [i.model_dump() for i in a] == [i.model_dump() for i in b]
    labels = Counter((i.model_extra or {})["meta_label"] for i in a)
    assert labels["valid"] == 12
    assert sum(labels[p] for p in PERTURBATIONS) + rep.skipped.get("incorrect_title", 0) == 12
    assert labels["fabricated"] + rep.skipped.get("fabricated_too_close", 0) == 4
    v = validate_items(a)
    assert not v.errors and not v.group_leakage  # satu karya = satu split
    by_seed = {s.doi: s for s in seeds()}
    for i in a:
        x = i.model_extra or {}
        s = by_seed[x["seed_doi"]]
        assert (i.error_origin == "natural") == (x["meta_label"] == "valid")
        if x["meta_label"] == "incorrect_year":
            assert 2 <= abs(int(str(i.publication_year)) - s.year) <= 6
        if x["meta_label"] == "incorrect_author":
            assert i.authors[0] != s.authors[0] and i.authors[1:] == s.authors[1:]
        if x["meta_label"] == "incorrect_venue":
            assert i.venue != s.venue
        if x["meta_label"] == "incorrect_title":
            assert 0.35 <= title_similarity(i.reference_title, s.title) < 0.80
        if x["meta_label"] == "invalid_doi":
            assert i.doi != s.doi and i.doi and i.doi.split("/")[0] == s.doi.split("/")[0]
            assert x["perturbation"]["resolves_in_crossref"] is None  # tidak dicek
        if x["meta_label"] == "fabricated":
            assert max(title_similarity(i.reference_title, w.title) for w in seeds()) < 0.75
            assert i.ground_truth == "suspected_fabricated"


def test_build_checks_fabricated_dois_do_not_resolve() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.path)
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        items, rep = build(seeds(), seed=7, check_client=c)
    assert rep.doi_checked and seen
    for i in items:
        p = (i.model_extra or {}).get("perturbation") or {}
        if "resolves_in_crossref" in p and i.doi:
            assert p["resolves_in_crossref"] is False


def _verifier_for(ss: list[SeedWork]):  # type: ignore[no-untyped-def]
    pubs = [pub(s) for s in ss]
    by = {s.doi: p for s, p in zip(ss, pubs, strict=True)}
    return verifier(*(Fake(pid, by_doi=by, search_items=pubs) for pid in ("crossref", "openalex", "s2")))


def test_end_to_end_m1_meta_metrics_and_policy_tuning() -> None:
    ss = seeds()
    items, _ = build(ss, seed=7, fabricated_every=3)
    ver = _verifier_for(ss)
    snap = {r.citation_id: r for r in asyncio.run(build_snapshot(items, ver, None))}
    preds = asyncio.run(
        run_items(items, PipelineConfig(method="M1"), ver, FakeModels(), snap, "snapshot")  # type: ignore[arg-type]
    )
    mm = meta_metrics(items, preds)
    errs = error_cases(items, preds)
    assert errs and all(
        e["meta_label"] != "valid" for e in errs
    )  # semua valid lolos; yang muncul: kasus lolos
    assert all(e["pred"] == "supported" for e in errs)
    assert mm.n == len(items) and mm.coverage == 1.0
    assert mm.valid_false_positive_rate == 0.0 and mm.valid_any_field_mismatch_rate == 0.0
    assert mm.fabricated_wrongly_found_rate == 0.0
    by = mm.by_label
    assert by["incorrect_year"].field_detected_strict == 1.0
    assert by["incorrect_venue"].field_detected_lenient == 1.0
    assert by["invalid_doi"].field_detected_strict == 1.0
    # kebijakan default: kesalahan tahun saja tidak menaikkan status ke INVALID_METADATA
    assert by["incorrect_year"].status.get("invalid_metadata", 0) < by["incorrect_year"].n
    val = [p for p in preds if p.split == "val"]
    res = tune(val, "M1", DecisionThresholds())
    assert (
        set(res.best) == {"invalid_metadata_min_severity", "fabrication_min_indicators"}
        and res.grid_size == 6
    )
    assert res.best["fabrication_min_indicators"] in (2, 3)


def test_cli_build_meta_and_metrics(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    seeds_path = tmp_path / "seeds.jsonl"
    seeds_path.write_text("\n".join(s.model_dump_json() for s in seeds()), encoding="utf-8")
    out = tmp_path / "ds.jsonl"
    assert lab_cli.main(["build-meta", str(seeds_path), "--out", str(out), "--seed", "7"]) == 0
    items = load_items(out)
    assert items and json.loads(out.with_suffix(".build.json").read_text())["items"] == len(items)
    assert "item ditulis" in capsys.readouterr().out
