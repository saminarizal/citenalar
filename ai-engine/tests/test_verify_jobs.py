"""Job verifikasi dokumen + laporan (model palsu; tanpa jaringan)."""

from __future__ import annotations

import asyncio
import base64
import csv
import io
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.academic_retrieval.registry import ProviderRegistry
from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token
from app.metadata_verification import ReferenceInput
from app.model_management import ModelManager, ModelUnavailable
from app.pipeline import PipelineConfig
from app.pipeline.jobs import VerificationManager, VerifyClaim, VerifyRequest
from app.reporting import to_csv, to_html, to_json

from .providers.helpers import Recorder, json_response, load_fixture
from .test_pipeline import FakeModels, verifier

HOST = "127.0.0.1:50004"
REF = ReferenceInput(doi="10.1038/nature14539", title="Deep learning", year=2015)
FAKE_REF = ReferenceInput(doi="10.9999/zzz", title="Nothing here at all title")


class Models(FakeModels):
    def require(self, mid: str) -> None:
        return None

    def tag(self, mid: str) -> str:
        return f"fake/{mid}@0"


def claims() -> list[VerifyClaim]:
    return [
        VerifyClaim(
            citation_id="c1",
            marker="[1]",
            claim="Convolutional variants improved object recognition in photographs and video.",
            reference_id="r1",
            reference=REF,
        ),
        VerifyClaim(
            citation_id="c2",
            marker="[1]",
            claim="Recurrent variants were effective for sequential inputs such as sentences.",
            reference_id="r1",
            reference=REF,
        ),
        VerifyClaim(
            citation_id="c3",
            marker="[2]",
            claim='=HYPERLINK("http://x") a claim about something',
            reference_id="r2",
            reference=FAKE_REF,
        ),
    ]


async def _done(vm: VerificationManager, job_id: str) -> None:
    job = vm.get(job_id)
    assert job is not None and job.task is not None
    await asyncio.wait_for(asyncio.shield(job.task), 10)


async def test_job_dedups_metadata_and_orders_results() -> None:
    calls = {"n": 0}
    base = verifier()

    async def counting(ref: ReferenceInput, providers: Any) -> Any:
        calls["n"] += 1
        return await type(base).verify(base, ref, providers)

    base.verify = counting  # type: ignore[method-assign]
    vm = VerificationManager(lambda: base, Models())  # type: ignore[arg-type]
    job = vm.start(
        VerifyRequest(
            claims=claims(),
            config=PipelineConfig(method="M7", providers=["crossref", "openalex", "s2"]),
            document_name="p.pdf",
        )
    )
    await _done(vm, job.id)
    st = job.status()
    assert st.state == "completed" and st.done == 3 and st.references_total == 2 and calls["n"] == 2
    assert [r.citation_id for r in job.ordered_results()] == ["c1", "c2", "c3"]
    assert st.counts == {"supported": 2, "suspected_fabricated": 1}
    assert st.models == {"embedding": "fake/minilm-l6-v2@0", "nli": "fake/deberta-v3-base-nli@0"}

    rows = list(csv.DictReader(io.StringIO(to_csv(job))))
    assert [r["final_status"] for r in rows] == ["supported", "supported", "suspected_fabricated"]
    assert rows[2]["claim"].startswith("'=")  # formula injection dinetralkan
    html = to_html(job)
    assert "Didukung" in html and "Diduga fabrikasi" in html and "<script" not in html
    assert "belum dikalibrasi" in html and "sementara" in html
    # legenda "Arti status": arti dan tindakan untuk status yang muncul, dalam bahasa sehari-hari
    assert "<h2>Arti status</h2>" in html and "Yang perlu dilakukan" in html
    assert "kemungkinan tidak ada" in html and "bukan tuduhan" in html
    assert to_json(job)["status"]["total"] == 3


async def test_missing_models_fail_fast(tmp_path: Path) -> None:
    vm = VerificationManager(lambda: verifier(), ModelManager(tmp_path))
    with pytest.raises(ModelUnavailable):
        vm.start(VerifyRequest(claims=claims(), config=PipelineConfig(method="M7")))
    job = vm.start(VerifyRequest(claims=claims(), config=PipelineConfig(method="M1", providers=["crossref"])))
    await _done(vm, job.id)
    assert job.status().state == "completed"


async def test_duplicate_citation_ids_rejected() -> None:
    vm = VerificationManager(lambda: verifier(), Models())  # type: ignore[arg-type]
    c = claims()
    with pytest.raises(ValueError):
        vm.start(VerifyRequest(claims=[c[0], c[0]], config=PipelineConfig(method="M1")))


async def test_cancel_keeps_finished_items() -> None:
    class Slow(Models):
        def nli(self, _: str | None = None) -> Any:
            inner = super().nli()

            class S:
                tag = inner.tag

                def predict(self, premises: list[str], h: str) -> Any:
                    time.sleep(0.3)
                    return inner.predict(premises, h)

            return S()

    vm = VerificationManager(lambda: verifier(), Slow())  # type: ignore[arg-type]
    job = vm.start(
        VerifyRequest(claims=claims()[:2], config=PipelineConfig(method="M7", providers=["crossref"]))
    )
    for _ in range(100):
        if job.results:
            break
        await asyncio.sleep(0.02)
    await vm.cancel(job.id)
    assert job.status().state == "cancelled" and 1 <= job.status().done <= 2


# ----------------------------------------------------------------- API
@pytest.fixture
def client(tmp_path: Path) -> Any:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.crossref.org" and req.url.path.endswith("nature14539"):
            return json_response(load_fixture("crossref", "doi_nature14539.json"))
        if req.url.host == "api.crossref.org" and "/works/" in req.url.path:
            return httpx.Response(404, text="Resource not found.")
        return json_response({"status": "ok", "message": {"total-results": 0, "items": []}})

    token = new_session_token()
    app = create_app(
        EngineSettings(data_dir=tmp_path),
        token,
        [HOST],
        registry=ProviderRegistry(transport=Recorder(handler).transport),
    )
    with TestClient(app, base_url=f"http://{HOST}") as c:
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


def _poll(c: TestClient, job_id: str) -> dict[str, Any]:
    for _ in range(200):
        st: dict[str, Any] = c.get(f"/v1/verify/{job_id}").json()
        if st["state"] != "running":
            return st
        time.sleep(0.02)
    raise AssertionError("job tidak selesai")


def test_api_verify_job_and_reports(client: TestClient) -> None:
    body = {
        "claims": [c.model_dump() for c in claims()],
        "config": {"method": "M1", "providers": ["crossref"]},
        "document_name": "paper.pdf",
    }
    r = client.post("/v1/verify", json=body)
    assert r.status_code == 202
    st = _poll(client, r.json()["job_id"])
    assert st["state"] == "completed" and st["total"] == 3 and st["references_total"] == 2
    page = client.get(f"/v1/verify/{st['job_id']}/results", params={"limit": 2}).json()
    assert [i["citation_id"] for i in page["items"]] == ["c1", "c2"]
    assert page["items"][0]["result"]["metadata"]["existence"] == "found"
    rep = client.get(f"/v1/verify/{st['job_id']}/report", params={"format": "csv"})
    assert rep.status_code == 200 and rep.headers["content-type"].startswith("text/csv")
    assert "attachment" in rep.headers["content-disposition"]
    html = client.get(f"/v1/verify/{st['job_id']}/report").text
    assert "<!DOCTYPE html>" in html and "paper.pdf" in html
    assert client.delete(f"/v1/jobs/{st['job_id']}").status_code == 200
    assert client.get("/v1/verify/nope").status_code == 404


def test_api_verify_requires_models_for_m7(client: TestClient) -> None:
    body = {"claims": [claims()[0].model_dump()], "config": {"method": "M7"}}
    r = client.post("/v1/verify", json=body)
    assert r.status_code == 409 and r.json()["error"]["code"] == "MODEL_NOT_INSTALLED"
    models = client.get("/v1/models").json()
    defaults = {m["spec"]["id"] for m in models["models"] if m["spec"]["default"]}
    assert defaults == {"minilm-l6-v2", "deberta-v3-base-nli"}
    assert {m["spec"]["id"] for m in models["models"]} >= {
        "deberta-v3-large-nli",
        "mdeberta-v3-base-nli-multi",
        "multilingual-e5-base",
        "bge-m3",
    }
    assert all(m["spec"]["revision"] for m in models["models"])
    assert models["active"] == {"embedding": "minilm-l6-v2", "nli": "deberta-v3-base-nli", "nli_id": None}
    assert models["ready"] is False
    # Model yang belum terpasang tidak bisa diaktifkan; peran yang salah ditolak.
    r = client.put("/v1/models/active", json={"nli": "deberta-v3-large-nli"})
    assert r.status_code == 409
    r = client.put("/v1/models/active", json={"nli": "multilingual-e5-base"})
    assert r.status_code == 400
    assert client.delete("/v1/models/minilm-l6-v2").json() == {"model_id": "minilm-l6-v2", "removed": False}
    assert client.delete("/v1/models/nope").status_code == 404


def test_parse_then_verify_flow(client: TestClient) -> None:
    md = (
        "# Intro\n\nDeep learning changed vision [1].\n\n# References\n\n"
        '[1] Y. LeCun, Y. Bengio, and G. Hinton, "Deep learning," Nature, vol. 521, 2015, doi: 10.1038/nature14539.\n'
    )
    ex = client.post(
        "/v1/documents/parse",
        json={"filename": "p.md", "content_base64": base64.b64encode(md.encode()).decode()},
    ).json()["extraction"]
    refs = {r["id"]: r for r in ex["references"]}
    claims_body = [
        {
            "citation_id": cl["citation_id"],
            "claim": cl["text"],
            "context": cl["context"],
            "reference_id": rid,
            "reference": {k: refs[rid][k] for k in ("raw", "doi", "title", "authors", "year", "venue")},
        }
        for cl in ex["claims"]
        for rid in cl["reference_ids"]
    ]
    st = _poll(
        client,
        client.post(
            "/v1/verify", json={"claims": claims_body, "config": {"method": "M1", "providers": ["crossref"]}}
        ).json()["job_id"],
    )
    assert st["counts"] == {"insufficient_evidence": 1}
