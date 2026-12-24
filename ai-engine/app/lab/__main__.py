"""CLI Lab: `python -m app.lab <perintah>` (docs/16 §5).

Alur standar:
  validate DATASET → snapshot DATASET → run --split val → tune → run --split test --thresholds TUNED → compare
Kredensial provider dari environment (lihat app/cli.py). Model dari --models-dir (unduh via API/desktop).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

from app.cli import registry_from_env
from app.decision_engine import DecisionThresholds
from app.lab import (
    Prediction,
    TuneResult,
    build_snapshot,
    compute_metrics,
    elapsed,
    environment_info,
    holm,
    load_items,
    load_snapshot,
    mcnemar_exact,
    now_id,
    paired_bootstrap_diff,
    run_items,
    set_seed,
    sha256_file,
    tune,
    validate_items,
    write_jsonl,
)
from app.metadata_verification import MetadataVerifier
from app.model_management import ModelManager
from app.pipeline import PipelineConfig


def _print(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2, default=str) + "\n")


def cmd_embed_calibrate(a: argparse.Namespace) -> int:
    """Pemetaan skala skor embedding kandidat → MiniLM (fit di val, dinilai di test).

    Lihat app.lab.embed_calibration."""
    from app.lab import embed_calibration as ec
    from app.model_management import REGISTRY, map_score

    items = load_items(Path(a.dataset))
    val = ec.build_pairs([i for i in items if i.split == "val"], a.seed)
    test = ec.build_pairs([i for i in items if i.split == "test"], a.seed)
    if a.limit:
        val, test = val[: a.limit], test[: a.limit]
    mm = ModelManager(Path(a.models_dir))
    ref = mm.embedder(ec.REFERENCE)
    ref_val, ref_test = ec.raw_scores(ref, val), ec.raw_scores(ref, test)
    lt = [y for _, _, y in test]
    out: dict[str, Any] = {
        "reference": ec.REFERENCE,
        "pairs": {"val": len(val), "test": len(test)},
        "tau": a.tau,
        ec.REFERENCE: {"auc": ec.auc(ref_test, lt), **ec.rates(ref_test, lt, a.tau)},
    }
    fixed = json.loads(Path(a.map_from).read_text(encoding="utf-8")) if a.map_from else {}
    for mid in a.models.split(","):
        emb = mm.embedder(mid)
        ct = ec.raw_scores(emb, test)
        if mid in fixed:
            pts = [tuple(p) for p in fixed[mid]["score_map"]]  # pemetaan dari set lain (mis. bahasa Inggris)
        else:
            pts = ec.fit_map(ec.raw_scores(emb, val), ref_val)
        spec = REGISTRY[mid].model_copy(update={"score_map": pts})
        mapped = [map_score(spec, x) for x in ct]
        out[mid] = {"score_map": pts, "auc": ec.auc(ct, lt), **ec.rates(mapped, lt, a.tau)}
        _print({mid: out[mid]})
    Path(a.out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    _print({k: v for k, v in out.items() if k == ec.REFERENCE})
    return 0


def cmd_footprint(a: argparse.Namespace) -> int:
    """Memori kerja (RSS) dan waktu per pasangan untuk tiap model, diukur di proses ini (CPU)."""
    import gc

    import psutil

    from app.model_management import REGISTRY

    proc = psutil.Process()
    premises = [
        "The intervention reduced the incidence of the outcome in the treated group compared with control."
    ] * 8
    claim = "The treatment lowers the rate of the outcome."
    out: dict[str, Any] = {}
    for mid in a.models.split(","):
        gc.collect()
        mm = ModelManager(Path(a.models_dir))
        before = proc.memory_info().rss
        t0 = time.perf_counter()
        if REGISTRY[mid].task == "nli":
            m = mm.nli(mid)
            load_s = time.perf_counter() - t0
            m.predict(premises[:1], claim)
            t1 = time.perf_counter()
            for _ in range(3):
                m.predict(premises, claim)
            per = (time.perf_counter() - t1) / (3 * len(premises))
        else:
            m = mm.embedder(mid)
            load_s = time.perf_counter() - t0
            m.encode(premises[:1])
            t1 = time.perf_counter()
            for _ in range(3):
                m.encode_query_passages(claim, premises)
            per = (time.perf_counter() - t1) / (3 * (len(premises) + 1))
        after = proc.memory_info().rss
        out[mid] = {
            "rss_delta_mb": round((after - before) / (1 << 20)),
            "load_s": round(load_s, 2),
            "ms_per_text": round(per * 1000, 1),
        }
        _print({mid: out[mid]})
        del m, mm
        gc.collect()
    Path(a.out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    return 0


def cmd_validate(a: argparse.Namespace) -> int:
    rep = validate_items(load_items(Path(a.dataset)))
    _print(rep.model_dump())
    return 1 if rep.errors else 0


def cmd_snapshot(a: argparse.Namespace) -> int:
    items = load_items(Path(a.dataset))
    providers = a.providers.split(",") if a.providers else None

    async def go() -> int:
        reg = registry_from_env()
        try:
            rows = await build_snapshot(items, MetadataVerifier(reg), providers, a.concurrency)
        finally:
            await reg.aclose()
        write_jsonl(Path(a.out), rows)
        found = sum(r.metadata.existence == "found" for r in rows)
        print(f"snapshot: {len(rows)} item, ditemukan {found}, ditulis ke {a.out}")
        return 0

    return asyncio.run(go())


def _load_preds(path: Path) -> list[Prediction]:
    return [
        Prediction.model_validate_json(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()
    ]


def _apply_tuned(cfg: PipelineConfig, path: Path) -> PipelineConfig:
    t = TuneResult.model_validate_json(path.read_text(encoding="utf-8"))
    if t.method != cfg.method:
        raise SystemExit(f"File ambang untuk {t.method}, bukan {cfg.method}.")
    profile = f"tuned:{sha256_file(path)[:8]}"
    policy = ("invalid_metadata_min_severity", "fabrication_min_indicators")
    th = cfg.thresholds.model_copy(
        update={
            **{k: v for k, v in t.best.items() if k.startswith("tau_") or k in policy},
            "profile": profile,
            "provisional": False,
        }
    )
    upd: dict[str, Any] = {"thresholds": th}
    if "similarity_threshold" in t.best:
        upd["similarity_threshold"] = t.best["similarity_threshold"]
    return cfg.model_copy(update=upd)


def cmd_run(a: argparse.Namespace) -> int:
    dataset = Path(a.dataset)
    items = load_items(dataset)
    if a.split != "all":
        items = [i for i in items if i.split == a.split]
    if a.limit:
        items = items[: a.limit]
    if not items:
        raise SystemExit("Tidak ada item untuk split ini.")
    cfg = PipelineConfig(
        method=a.method,
        retrieval=a.retrieval,
        top_k=a.top_k,
        providers=a.providers.split(",") if a.providers else None,
        embedding_model=a.embedding_model,
        nli_model=a.nli_model,
    )
    if a.thresholds:
        cfg = _apply_tuned(cfg, Path(a.thresholds))
    elif a.split == "test" and a.method != "M1":
        print(
            "PERINGATAN: split test dijalankan dengan ambang provisional (belum di-tune pada val).",
            file=sys.stderr,
        )
    snapshot = load_snapshot(Path(a.snapshot)) if a.snapshot else None
    if a.metadata_source == "snapshot" and snapshot is None:
        raise SystemExit("--snapshot wajib untuk metadata_source=snapshot.")
    set_seed(a.seed)
    models = ModelManager(Path(a.models_dir))
    reg = registry_from_env()
    corpus = None
    if a.method == "M2":
        # TF-IDF di-fit tanpa label pada teks publikasi semua item split yang dijalankan
        corpus = [x for i in items for x in (i.reference_title, i.abstract, i.evidence_text) if x]
        if snapshot:
            corpus += [s.metadata.matched.abstract or "" for s in snapshot.values() if s.metadata.matched]

    async def go() -> list[Prediction]:
        try:
            return await run_items(
                items, cfg, MetadataVerifier(reg), models, snapshot, a.metadata_source, corpus
            )
        finally:
            await reg.aclose()

    t0 = time.perf_counter()
    preds = asyncio.run(go())
    out = Path(a.out_dir) / now_id(a.method)
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / "predictions.jsonl", preds)
    gold, pred = [p.gold for p in preds], [p.pred for p in preds]
    metrics: dict[str, Any] = {"all": compute_metrics(gold, pred, seed=a.seed).model_dump()}
    for origin in sorted({p.error_origin for p in preds}):
        sub = [p for p in preds if p.error_origin == origin]
        metrics[origin] = compute_metrics(
            [p.gold for p in sub], [p.pred for p in sub], seed=a.seed
        ).model_dump()
    if a.method in ("M6", "M7"):
        from app.lab.calibration import calibration_metrics

        metrics["calibration"] = calibration_metrics(preds)
    if any((i.model_extra or {}).get("meta_label") for i in items):
        from app.lab.ds_meta import meta_metrics

        metrics["meta"] = meta_metrics(items, preds).model_dump()
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    model_tags = {}
    if a.method in ("M3", "M6", "M7"):
        from app.model_management import DEFAULTS

        model_tags = {"embedding": models.tag(DEFAULTS["embedding"])}
        if a.method != "M3":
            model_tags["nli"] = models.tag(DEFAULTS["nli"])
    config = {
        "run_id": out.name,
        "method": a.method,
        "split": a.split,
        "n_items": len(items),
        "metadata_source": a.metadata_source,
        "pipeline_config": cfg.model_dump(),
        "dataset": {"path": str(dataset), "sha256": sha256_file(dataset)},
        "snapshot": {
            "path": a.snapshot,
            "sha256": sha256_file(Path(a.snapshot)) if a.snapshot else None,
            "dates": sorted({s.snapshot_at[:10] for s in snapshot.values()}) if snapshot else None,
        },
        "thresholds_file": a.thresholds,
        "seed": a.seed,
        "models": model_tags,
        "environment": environment_info(models),
        "duration_s": elapsed(t0),
        "mean_item_ms": round(sum(p.timings_ms.get("total", 0) for p in preds) / len(preds), 1),
    }
    (out / "config.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )
    m = metrics["all"]
    print(
        f"{out}: n={m['n']} macro-F1={m['macro_f1']} CI95={m['macro_f1_ci95']} "
        f"akurasi={m['accuracy']} abstain={m['abstention_rate']}"
    )
    if "meta" in metrics:
        mm = metrics["meta"]
        print(
            f"  metadata: coverage={mm['coverage']} FPR-valid={mm['valid_false_positive_rate']} "
            f"deteksi-fabrikasi={mm['fabricated_detection_rate']} "
            + " ".join(
                f"{k}={v['field_detected_strict']}"
                for k, v in mm["by_label"].items()
                if v["field_detected_strict"] is not None
            )
        )
    return 0


def cmd_tune(a: argparse.Namespace) -> int:
    run_dir = Path(a.run)
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    res = tune(
        _load_preds(run_dir / "predictions.jsonl"),
        cfg["method"],
        DecisionThresholds(**cfg["pipeline_config"]["thresholds"]),
    )
    res.dataset_sha256 = cfg["dataset"]["sha256"]
    Path(a.out).write_text(res.model_dump_json(indent=2), encoding="utf-8")
    print(
        f"ambang terbaik {res.best} → macro-F1 val {res.best_score} "
        f"(grid {res.grid_size}); ditulis ke {a.out}"
    )
    return 0


def cmd_metrics(a: argparse.Namespace) -> int:
    preds = _load_preds(Path(a.predictions))
    _print(compute_metrics([p.gold for p in preds], [p.pred for p in preds]).model_dump())
    return 0


def cmd_calibrate(a: argparse.Namespace) -> int:
    """Fit kalibrator (Platt + isotonik) dari run split val."""
    from app.lab.calibration import fit_calibrators

    cals = fit_calibrators(_load_preds(Path(a.run) / "predictions.jsonl"))
    if not cals:
        raise SystemExit("Tidak cukup skor NLI berlabel campuran di run ini untuk fit kalibrator.")
    Path(a.out).write_text(
        json.dumps([c.model_dump() for c in cals], indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"{len(cals)} kalibrator ditulis ke {a.out}")
    return 0


def cmd_calibration_eval(a: argparse.Namespace) -> int:
    """Kalibrasi skor mentah vs hasil kalibrator pada run lain (biasanya test)."""
    from app.lab.calibration import Calibrator, evaluate_calibrators

    cals = [Calibrator(**c) for c in json.loads(Path(a.calibrators).read_text(encoding="utf-8"))]
    res = evaluate_calibrators(_load_preds(Path(a.run) / "predictions.jsonl"), cals)
    _print(res)
    for t, row in res.items():
        assert isinstance(row, dict)
        print(
            f"{t}: " + " ".join(f"{k} ECE={v['ece']} Brier={v['brier']}" for k, v in row.items()),
            file=sys.stderr,
        )
    return 0


def cmd_compare(a: argparse.Namespace) -> int:
    base = _load_preds(Path(a.baseline) / "predictions.jsonl")
    base_by = {p.citation_id: p for p in base}
    rows = {}
    pvals = {}
    for other in a.others:
        o = {p.citation_id: p for p in _load_preds(Path(other) / "predictions.jsonl")}
        ids = sorted(set(base_by) & set(o))
        if len(ids) != len(base_by):
            print(f"PERINGATAN: {other} hanya berbagi {len(ids)} item dengan baseline.", file=sys.stderr)
        gold = [base_by[i].gold for i in ids]
        pa, pb = [base_by[i].pred for i in ids], [o[i].pred for i in ids]
        b01, b10, p = mcnemar_exact(
            [x == g for x, g in zip(pa, gold, strict=True)], [x == g for x, g in zip(pb, gold, strict=True)]
        )
        diff, ci = paired_bootstrap_diff(gold, pa, pb)
        rows[other] = {
            "n": len(ids),
            "macro_f1_diff": diff,
            "diff_ci95": ci,
            "mcnemar_b01": b01,
            "mcnemar_b10": b10,
            "p": round(p, 6),
        }
        pvals[other] = p
    for k, v in holm(pvals).items():
        rows[k]["p_holm"] = v
    _print({"baseline": a.baseline, "comparisons": rows})
    return 0


def cmd_import_scifact(a: argparse.Namespace) -> int:
    from app.lab.scifact import convert

    items = convert(Path(a.data_dir))
    write_jsonl(Path(a.out), items)
    rep = validate_items(items)
    print(f"{len(items)} item ditulis ke {a.out}; per split: {rep.by_split}")
    for w in rep.warnings:
        print(f"  ! {w}")
    return 0


def cmd_translate_claims(a: argparse.Namespace) -> int:
    from app.lab.translate import translate_claims

    items = translate_claims(load_items(Path(a.dataset)), a.model)
    write_jsonl(Path(a.out), items)
    for i in items[:5]:
        print(f"{i.claim_text_en!r} → {i.claim_text!r}")  # type: ignore[attr-defined]
    print(f"{len(items)} item ditulis ke {a.out} (klaim diterjemahkan mesin ke bahasa Indonesia)")
    return 0


def cmd_fetch_crossref(a: argparse.Namespace) -> int:
    import os

    from app.lab.ds_meta import fetch_crossref_sample

    seeds = fetch_crossref_sample(
        a.n, from_year=a.from_year, until_year=a.until_year, mailto=os.environ.get("CITENALAR_CONTACT_EMAIL")
    )
    write_jsonl(Path(a.out), seeds)
    print(
        f"{len(seeds)} karya seed ditulis ke {a.out} "
        "(bekukan berkas ini; sampel Crossref tidak dapat di-seed)"
    )
    return 0 if len(seeds) >= a.n else 1


def cmd_build_meta(a: argparse.Namespace) -> int:
    import os

    import httpx

    from app.lab.ds_meta import SeedWork, build

    seeds = [
        SeedWork.model_validate_json(x)
        for x in Path(a.seeds).read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    client = None
    if a.check_doi:
        email = os.environ.get("CITENALAR_CONTACT_EMAIL")
        client = httpx.Client(
            timeout=30,
            params={"mailto": email} if email else None,
            headers={"User-Agent": f"CiteNalar-Lab/0.1 (mailto:{email})" if email else "CiteNalar-Lab/0.1"},
        )
    try:
        items, report = build(seeds, seed=a.seed, check_client=client)
    finally:
        if client:
            client.close()
    write_jsonl(Path(a.out), items)
    rep = validate_items(items)
    report_path = Path(a.out).with_suffix(".build.json")
    report_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    print(f"{len(items)} item ditulis ke {a.out}; label {report.by_label}; split {report.by_split}")
    for e in rep.errors:
        print(f"  x {e}")
    return 1 if rep.errors else 0


def cmd_meta_metrics(a: argparse.Namespace) -> int:
    from app.lab.ds_meta import meta_metrics

    items = load_items(Path(a.dataset))
    _print(meta_metrics(items, _load_preds(Path(a.run) / "predictions.jsonl")).model_dump())
    return 0


def _read_cands(path: Path) -> list[Any]:
    from app.lab.annotation import Candidate

    return [
        Candidate.model_validate_json(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()
    ]


def _read_ann_files(paths: list[str]) -> dict[str, Any]:
    from app.lab.annotation import read_annotations

    out = {}
    for f in paths:
        ann, errors = read_annotations(Path(f).read_text(encoding="utf-8-sig"))
        for e in errors:
            print(f"  ! {Path(f).name}: {e}", file=sys.stderr)
        if errors:
            raise SystemExit(f"Perbaiki {len(errors)} galat di {f} dulu.")
        out[Path(f).stem] = ann
    return out


def cmd_candidates(a: argparse.Namespace) -> int:
    from app.lab.annotation import candidates_from_document

    providers = a.providers.split(",") if a.providers else None
    docs = [(Path(d).name, Path(d).read_bytes()) for d in a.documents]

    async def go() -> list[Any]:
        reg = registry_from_env()
        rows: list[Any] = []
        try:
            for name, data in docs:
                cands, rep = await candidates_from_document(
                    data, name, MetadataVerifier(reg), providers, a.license
                )
                print(f"{name}: {rep.kept}/{rep.pairs} pasangan dipakai; dilewati {rep.skipped}")
                rows += cands
        finally:
            await reg.aclose()
        return rows

    rows = asyncio.run(go())
    write_jsonl(Path(a.out), rows)
    print(f"{len(rows)} kandidat ditulis ke {a.out}")
    return 0


def cmd_annotate_export(a: argparse.Namespace) -> int:
    import random

    from app.lab.annotation import export_csv

    cands = _read_cands(Path(a.candidates))
    if a.sample and a.sample < len(cands):
        cands = random.Random(a.seed).sample(cands, a.sample)  # sampel sama untuk semua anotator
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(export_csv(cands, a.annotator, a.seed), encoding="utf-8-sig")  # BOM: Excel membaca UTF-8
    print(f"{len(cands)} item untuk anotator {a.annotator} ditulis ke {out}")
    return 0


def cmd_agreement(a: argparse.Namespace) -> int:
    import csv

    from app.lab.annotation import agreement

    rep = agreement(_read_ann_files(a.annotations))
    _print(rep.model_dump())
    if a.adjudication_template:
        with Path(a.adjudication_template).open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["item_id", *(f"label_{n}" for n in rep.annotators), "label", "note"])
            for d in rep.disagreements:
                w.writerow([d["item_id"], *(d.get(n, "") for n in rep.annotators), "", ""])
        print(
            f"{len(rep.disagreements)} item untuk adjudikasi ditulis ke {a.adjudication_template}",
            file=sys.stderr,
        )
    return 0


def cmd_adjudicate(a: argparse.Namespace) -> int:
    from app.lab.annotation import adjudicate, read_annotations

    ann = _read_ann_files(a.annotations)
    adj: dict[str, Any] = {}
    if a.adjudication:
        adj, errors = read_annotations(Path(a.adjudication).read_text(encoding="utf-8-sig"))
        if errors:
            raise SystemExit("Galat di berkas adjudikasi: " + "; ".join(errors))
    items, stats = adjudicate(_read_cands(Path(a.candidates)), ann, adj, dataset_version=a.version)
    write_jsonl(Path(a.out), items)
    rep = validate_items(items)
    print(f"{len(items)} item berlabel ditulis ke {a.out}; {stats}; per split {rep.by_split}")
    return 1 if stats.get("needs_adjudication") else 0


def cmd_meta_errors(a: argparse.Namespace) -> int:
    from app.lab.ds_meta import error_cases

    _print(error_cases(load_items(Path(a.dataset)), _load_preds(Path(a.run) / "predictions.jsonl"), a.limit))
    return 0


def cmd_llm_judge(a: argparse.Namespace) -> int:
    """Baseline M4/M5 lewat endpoint kompatibel OpenAI (khusus eksperimen, D7). Kunci dari env."""
    import os
    from urllib.parse import urlparse

    from app.lab import llm_judge as lj

    base = os.environ.get(a.base_url_env, "").strip()
    key = os.environ.get(a.api_key_env, "").strip()
    if not base or not key:
        raise SystemExit(f"Env {a.base_url_env} / {a.api_key_env} kosong.")
    items = load_items(Path(a.dataset))
    if a.split != "all":
        items = [i for i in items if i.split == a.split]
    if a.limit:
        items = items[: a.limit]
    if not items:
        raise SystemExit("Tidak ada item untuk split ini.")
    ep = lj.Endpoint(base_url=base, api_key=key, model=a.model, allow_http=a.allow_http)
    if not a.skip_status_check:
        status = asyncio.run(lj.check_status(ep))
        print(
            f"Status endpoint LLM: {status.state} - {status.message}"
            + (f" ({status.detail})" if status.detail else "")
        )
        if status.state != "connected":
            print("Eksperimen tidak dimulai. Tidak ada item yang dicatat.")
            return 3
    reuse = lj.load_reusable(Path(a.resume), a.model, a.method) if a.resume else None
    if reuse is not None:
        print(f"Melanjutkan {a.resume}: {len(reuse)} item dipakai ulang, sisanya dikirim lagi.")
    t0 = time.perf_counter()
    rows = asyncio.run(
        lj.judge_items(
            items,
            ep,
            a.method,
            concurrency=a.concurrency,
            max_tokens=a.max_tokens,
            retries=a.retries,
            reuse=reuse,
        )
    )
    preds, traces = [p for p, _ in rows], [t for _, t in rows]
    out = Path(a.out_dir) / now_id(a.method)
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / "predictions.jsonl", preds)
    write_jsonl(out / "trace.jsonl", traces)
    metrics = {
        "all": compute_metrics([p.gold for p in preds], [p.pred for p in preds], seed=a.seed).model_dump()
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = lj.summarize(traces)
    u = urlparse(base)
    config = {
        "run_id": out.name,
        "method": a.method,
        "split": a.split,
        "n_items": len(items),
        "llm": {
            "model_requested": a.model,
            "endpoint_host": u.hostname,
            "endpoint_scheme": u.scheme,
            "temperature": 0,
            "max_tokens": a.max_tokens,
            "prompt_version": lj.PROMPT_VERSION,
            "prompt_sha256": lj.prompt_sha256(),
            "system_prompt": lj.SYSTEM,
            "user_template": lj.PROMPTS[a.method],
            "label_map": lj.LABEL_MAP,
            "unparsed_label": lj.PARSE_FAILED,
        },
        "summary": summary,
        "dataset": {"path": a.dataset, "sha256": sha256_file(Path(a.dataset))},
        "seed": a.seed,
        "resumed_from": a.resume,
        "reused_items": len(reuse or {}),
        "duration_s": elapsed(t0),
    }
    (out / "config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    skipped = summary["skipped_offline"]
    if skipped:
        config["aborted"] = True
        (out / "config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"PERINGATAN: endpoint terputus di tengah run; {skipped} item belum dikirim. "
            "Run ini BELUM lengkap dan metriknya jangan dipakai. "
            f"Lanjutkan setelah server menyala: --resume {out}"
        )
    m = metrics["all"]
    print(
        f"{out}: n={m['n']} macro-F1={m['macro_f1']} CI95={m['macro_f1_ci95']} "
        f"akurasi={m['accuracy']} abstain={m['abstention_rate']}"
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 4 if skipped else 0


def cmd_llm_status(a: argparse.Namespace) -> int:
    """Cek apakah endpoint LLM (mis. 9Router) menyala dan modelnya menjawab. Exit 0 = terhubung, 3 = tidak."""
    import os

    from app.lab import llm_judge as lj

    base = os.environ.get(a.base_url_env, "").strip()
    key = os.environ.get(a.api_key_env, "").strip()
    if not base or not key:
        print(f"Belum dikonfigurasi: env {a.base_url_env} / {a.api_key_env} kosong.")
        return 3
    ep = lj.Endpoint(base_url=base, api_key=key, model=a.model, allow_http=a.allow_http)
    st = asyncio.run(lj.check_status(ep))
    print(f"{st.state}: {st.message}")
    print(json.dumps(st.model_dump(exclude_none=True), ensure_ascii=False))
    return 0 if st.state == "connected" else 3


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.lab")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("dataset")
    v.set_defaults(fn=cmd_validate)
    s = sub.add_parser("snapshot")
    s.add_argument("dataset")
    s.add_argument("--out", required=True)
    s.add_argument("--providers")
    s.add_argument("--concurrency", type=int, default=4)
    s.set_defaults(fn=cmd_snapshot)
    r = sub.add_parser("run")
    r.add_argument("--dataset", required=True)
    r.add_argument("--method", required=True, choices=["M1", "M2", "M3", "M6", "M7"])
    r.add_argument("--split", default="val", choices=["train", "val", "test", "all"])
    r.add_argument("--metadata-source", default="snapshot", choices=["snapshot", "provided"])
    r.add_argument("--snapshot")
    r.add_argument("--thresholds")
    r.add_argument("--retrieval", default="hybrid", choices=["hybrid", "bm25", "dense"])
    r.add_argument("--top-k", type=int, default=5)
    r.add_argument("--providers")
    r.add_argument("--seed", type=int, default=13)
    r.add_argument("--limit", type=int, default=0)
    r.add_argument("--models-dir", default="engine-data")
    r.add_argument("--out-dir", default="runs")
    r.add_argument("--embedding-model", default=None, help="id model embedding (default: model default)")
    r.add_argument("--nli-model", default=None, help="id model NLI (default: model default)")
    r.set_defaults(fn=cmd_run)
    t = sub.add_parser("tune")
    t.add_argument("run")
    t.add_argument("--out", required=True)
    t.set_defaults(fn=cmd_tune)
    m = sub.add_parser("metrics")
    m.add_argument("predictions")
    m.set_defaults(fn=cmd_metrics)
    c = sub.add_parser("compare")
    c.add_argument("baseline")
    c.add_argument("others", nargs="+")
    c.set_defaults(fn=cmd_compare)
    ca = sub.add_parser("calibrate", help="fit kalibrator skor NLI dari run split val")
    ca.add_argument("run")
    ca.add_argument("--out", required=True)
    ca.set_defaults(fn=cmd_calibrate)
    ce = sub.add_parser("calibration-eval", help="ECE/Brier mentah vs terkalibrasi pada run lain")
    ce.add_argument("run")
    ce.add_argument("--calibrators", required=True)
    ce.set_defaults(fn=cmd_calibration_eval)
    i = sub.add_parser("import-scifact")
    i.add_argument("data_dir")
    i.add_argument("--out", required=True)
    i.set_defaults(fn=cmd_import_scifact)
    f = sub.add_parser("fetch-crossref-sample")
    f.add_argument("--n", type=int, default=250)
    f.add_argument("--from-year", type=int, default=2000)
    f.add_argument("--until-year", type=int, default=2024)
    f.add_argument("--out", required=True)
    f.set_defaults(fn=cmd_fetch_crossref)
    b = sub.add_parser("build-meta")
    b.add_argument("seeds")
    b.add_argument("--out", required=True)
    b.add_argument("--seed", type=int, default=13)
    b.add_argument("--check-doi", action="store_true", help="pastikan DOI rekaan tidak terdaftar di Crossref")
    b.set_defaults(fn=cmd_build_meta)
    mm = sub.add_parser("meta-metrics")
    mm.add_argument("run")
    mm.add_argument("--dataset", required=True)
    mm.set_defaults(fn=cmd_meta_metrics)
    me = sub.add_parser("meta-errors", help="kasus galat DS-META (nilai mentah; hanya untuk sumber CC0)")
    me.add_argument("run")
    me.add_argument("--dataset", required=True)
    me.add_argument("--limit", type=int, default=50)
    me.set_defaults(fn=cmd_meta_errors)
    ecp = sub.add_parser("embed-calibrate", help="pemetaan skala skor embedding kandidat ke MiniLM")
    ecp.add_argument("--dataset", required=True)
    ecp.add_argument("--models", required=True, help="id model embedding, dipisah koma")
    ecp.add_argument("--models-dir", default="engine-data")
    ecp.add_argument("--tau", type=float, default=0.25)
    ecp.add_argument("--seed", type=int, default=13)
    ecp.add_argument("--limit", type=int, default=0)
    ecp.add_argument("--out", required=True)
    ecp.add_argument("--map-from", default=None, help="pakai score_map dari keluaran embed-calibrate lain")
    ecp.set_defaults(fn=cmd_embed_calibrate)
    tr = sub.add_parser("translate-claims", help="terjemahkan klaim ke bahasa Indonesia (MT, data silver)")
    tr.add_argument("dataset")
    tr.add_argument("--out", required=True)
    tr.add_argument("--model", default="Helsinki-NLP/opus-mt-en-id")
    tr.set_defaults(fn=cmd_translate_claims)
    fp = sub.add_parser("footprint", help="RSS dan waktu per teks tiap model")
    fp.add_argument("--models", required=True)
    fp.add_argument("--models-dir", default="engine-data")
    fp.add_argument("--out", required=True)
    fp.set_defaults(fn=cmd_footprint)
    cd = sub.add_parser("candidates", help="pasangan klaim–referensi dari dokumen OA untuk dianotasi")
    cd.add_argument("documents", nargs="+")
    cd.add_argument("--out", required=True)
    cd.add_argument("--license", help="lisensi dokumen sumber, mis. 'CC BY 4.0'")
    cd.add_argument("--providers")
    cd.set_defaults(fn=cmd_candidates)
    ae = sub.add_parser("annotate-export")
    ae.add_argument("candidates")
    ae.add_argument("--annotator", required=True)
    ae.add_argument("--out", required=True)
    ae.add_argument("--sample", type=int, default=0, help="ambil N item acak (pilot: 50)")
    ae.add_argument("--seed", type=int, default=13)
    ae.set_defaults(fn=cmd_annotate_export)
    ag = sub.add_parser("agreement")
    ag.add_argument("annotations", nargs="+", help="CSV terisi; nama berkas = ID anotator")
    ag.add_argument("--adjudication-template")
    ag.set_defaults(fn=cmd_agreement)
    ad = sub.add_parser("adjudicate")
    ad.add_argument("candidates")
    ad.add_argument("--annotations", nargs="+", required=True)
    ad.add_argument("--adjudication")
    ad.add_argument("--out", required=True)
    ad.add_argument("--version", default="ds-support-pilot-0.1.0")
    ad.set_defaults(fn=cmd_adjudicate)
    lj = sub.add_parser("llm-judge", help="baseline M4/M5 lewat endpoint LLM kompatibel OpenAI (D7)")
    lj.add_argument("--dataset", required=True)
    lj.add_argument("--method", required=True, choices=["M4", "M5"])
    lj.add_argument("--split", default="test", choices=["train", "val", "test", "all"])
    lj.add_argument("--model", required=True)
    lj.add_argument("--base-url-env", default="LLM_BASE_URL")
    lj.add_argument("--api-key-env", default="LLM_API_KEY")
    lj.add_argument("--allow-http", action="store_true", help="izinkan endpoint http (tidak terenkripsi)")
    lj.add_argument("--concurrency", type=int, default=3)
    lj.add_argument("--max-tokens", type=int, default=4096)
    lj.add_argument("--retries", type=int, default=6)
    lj.add_argument("--resume", help="direktori run sebelumnya: item yang berhasil dipakai ulang")
    lj.add_argument(
        "--skip-status-check", action="store_true", help="lewati cek status endpoint sebelum mulai"
    )
    ls = sub.add_parser("llm-status", help="cek status koneksi endpoint LLM (mis. 9Router)")
    ls.add_argument("--model", required=True)
    ls.add_argument("--base-url-env", default="LLM_BASE_URL")
    ls.add_argument("--api-key-env", default="LLM_API_KEY")
    ls.add_argument("--allow-http", action="store_true")
    ls.set_defaults(fn=cmd_llm_status)
    lj.add_argument("--limit", type=int, default=0)
    lj.add_argument("--seed", type=int, default=13)
    lj.add_argument("--out-dir", default="runs")
    lj.set_defaults(fn=cmd_llm_judge)
    a = ap.parse_args(argv)
    return int(a.fn(a))


if __name__ == "__main__":
    raise SystemExit(main())
