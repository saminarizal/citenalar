"""Baseline LLM M4/M5 (Lab, D7): parsing, pencatatan model, galat — tanpa jaringan (MockTransport)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.lab import LabItem
from app.lab import llm_judge as lj


def _item(i: int, gold: str = "supported") -> LabItem:
    return LabItem(
        citation_id=f"x-{i}",
        claim_text=f"Klaim sintetis {i}.",
        reference_title="Judul sintetis",
        abstract="Abstrak sintetis yang tidak boleh terkirim pada M4.",
        ground_truth=gold,
        split="test",
        source_group="g",
    )


def _reply(content: str | None, model: str = "nvidia/model-a") -> dict[str, object]:
    return {
        "model": model,
        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 20,
            "completion_tokens_details": {"reasoning_tokens": 5},
        },
    }


def test_parse_content() -> None:
    assert lj.parse_content('{"label": "SUPPORT", "rationale": "ok"}') == ("SUPPORT", "ok")
    assert lj.parse_content('Here: {"label":"not enough info"}')[0] == "NOT_ENOUGH_INFO"
    assert lj.parse_content("Final answer: CONTRADICT") == ("CONTRADICT", None)
    assert lj.parse_content("SUPPORT or CONTRADICT?") == (None, None)  # ambigu → tidak ditebak
    assert lj.parse_content("") == (None, None)


def test_prompts_fixed_and_m4_has_no_abstract() -> None:
    it = _item(1)
    assert "Abstract" not in lj.user_message("M4", it) and it.abstract not in lj.user_message("M4", it)
    assert it.abstract in lj.user_message("M5", it)
    assert len(lj.prompt_sha256()) == 64 and lj.prompt_sha256() == lj.prompt_sha256()


def test_http_requires_explicit_opt_in() -> None:
    ep = lj.Endpoint(base_url="http://203.0.113.5:20128/v1", api_key="k", model="m")
    with pytest.raises(ValueError):
        ep.check()
    lj.Endpoint(base_url="http://203.0.113.5:20128/v1", api_key="k", model="m", allow_http=True).check()


def test_judge_items_records_answering_model_and_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lj, "BACKOFF", 0.0)
    seen: list[dict[str, object]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        seen.append(body)
        assert req.headers["authorization"] == "Bearer rahasia"
        claim = body["messages"][1]["content"]
        if "Klaim sintetis 0." in claim:
            return httpx.Response(200, json=_reply('{"label": "SUPPORT", "rationale": "r"}'))
        if "Klaim sintetis 1." in claim:
            return httpx.Response(200, json=_reply('{"label": "CONTRADICT"}', model="nvidia/model-b"))
        if "Klaim sintetis 2." in claim:
            return httpx.Response(200, json=_reply(None))  # reasoning menghabiskan token: isi kosong
        return httpx.Response(410, json={"error": {"message": "model end of life"}})

    ep = lj.Endpoint(base_url="https://router.example/v1", api_key="rahasia", model="CiteNalar")
    rows = asyncio.run(
        lj.judge_items(
            [_item(i) for i in range(4)],
            ep,
            "M5",
            retries=1,
            progress_every=0,
            transport=httpx.MockTransport(handler),
        )
    )
    preds = [p.pred for p, _ in rows]
    traces = [t for _, t in rows]
    assert preds == ["supported", "contradictory", "unverified", "unverified"]
    assert traces[1].model_answered == "nvidia/model-b"
    assert traces[2].attempts == 2 and not traces[2].parse_ok  # diulang sekali, tetap gagal
    assert traces[3].attempts == 1 and traces[3].error and "410" in traces[3].error  # 410 tidak diulang
    assert all(b["temperature"] == 0 and b["stream"] is False and b["model"] == "CiteNalar" for b in seen)
    s = lj.summarize(traces)
    assert s["parse_ok"] == 2 and s["failed"] == 2
    assert s["models_answered"]["nvidia/model-b"] == 1
    assert "rahasia" not in json.dumps([t.model_dump() for t in traces])


def test_transient_upstream_errors_are_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lj, "BACKOFF", 0.0)
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:  # 9Router membungkus galat upstream sementara sebagai 400
            return httpx.Response(
                400, text='{"error":{"message":"Upstream request failed: Model is unavailable."}}'
            )
        return httpx.Response(200, json=_reply('{"label": "NOT_ENOUGH_INFO"}'))

    ep = lj.Endpoint(base_url="https://router.example/v1", api_key="k", model="CiteNalar")
    rows = asyncio.run(
        lj.judge_items(
            [_item(9)], ep, "M5", retries=3, progress_every=0, transport=httpx.MockTransport(handler)
        )
    )
    assert rows[0][0].pred == "insufficient_evidence" and rows[0][1].attempts == 3
    assert lj.transient(400, "Model is unavailable") and not lj.transient(400, "invalid model name")
    assert lj.transient(429, "") and lj.transient(503, "") and not lj.transient(410, "end of life")


def test_resume_reuses_only_successful_items(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lj, "BACKOFF", 0.0)
    from app.lab import write_jsonl

    items = [_item(0), _item(1)]
    ok = lj.Trace(
        citation_id="x-0", model_requested="CiteNalar", model_answered="m", label_raw="SUPPORT", parse_ok=True
    )
    bad = lj.Trace(citation_id="x-1", model_requested="CiteNalar", error="HTTP 400: unavailable")
    write_jsonl(
        tmp_path / "predictions.jsonl",
        [lj.to_prediction(items[0], ok, "M5"), lj.to_prediction(items[1], bad, "M5")],
    )
    write_jsonl(tmp_path / "trace.jsonl", [ok, bad])
    cfg = {"method": "M5", "llm": {"model_requested": "CiteNalar", "prompt_sha256": lj.prompt_sha256()}}
    (tmp_path / "config.json").write_text(json.dumps(cfg))
    reuse = lj.load_reusable(tmp_path, "CiteNalar", "M5")
    assert set(reuse) == {"x-0"}
    with pytest.raises(ValueError):
        lj.load_reusable(tmp_path, "model-lain", "M5")
    sent: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        sent.append(json.loads(req.content)["messages"][1]["content"])
        return httpx.Response(200, json=_reply('{"label": "CONTRADICT"}'))

    ep = lj.Endpoint(base_url="https://router.example/v1", api_key="k", model="CiteNalar")
    rows = asyncio.run(
        lj.judge_items(items, ep, "M5", progress_every=0, transport=httpx.MockTransport(handler), reuse=reuse)
    )
    assert [p.pred for p, _ in rows] == ["supported", "contradictory"]
    assert len(sent) == 1 and "Klaim sintetis 1." in sent[0]


def _ep() -> lj.Endpoint:
    return lj.Endpoint(base_url="https://router.example/v1", api_key="k", model="CiteNalar")


def test_status_offline_when_server_is_off() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=req)

    st = asyncio.run(lj.check_status(_ep(), transport=httpx.MockTransport(handler)))
    assert st.state == "offline" and "mati" in st.message


def test_status_states() -> None:
    def make(models: int, chat: int, text: str = "") -> httpx.MockTransport:
        def handler(req: httpx.Request) -> httpx.Response:
            if req.url.path.endswith("/models"):
                return httpx.Response(models, json={"data": [{"id": "CiteNalar"}]})
            if chat == 200:
                return httpx.Response(200, json=_reply("OK", model="nvidia/x"))
            return httpx.Response(chat, text=text)

        return httpx.MockTransport(handler)

    ok = asyncio.run(lj.check_status(_ep(), transport=make(200, 200)))
    assert ok.state == "connected" and ok.answered_by == "nvidia/x" and ok.model_listed is True
    assert asyncio.run(lj.check_status(_ep(), transport=make(401, 200))).state == "unauthorized"
    busy = make(200, 400, '{"error":{"message":"Upstream request failed: Model is unavailable."}}')
    assert asyncio.run(lj.check_status(_ep(), transport=busy)).state == "model_unavailable"
    assert asyncio.run(lj.check_status(_ep(), transport=make(500, 200))).state == "error"


def test_server_switched_off_mid_run_skips_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lj, "BACKOFF", 0.0)
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] <= 2:
            return httpx.Response(200, json=_reply('{"label": "SUPPORT"}'))
        raise httpx.ConnectError("connection refused", request=req)

    rows = asyncio.run(
        lj.judge_items(
            [_item(i) for i in range(10)],
            _ep(),
            "M5",
            concurrency=1,
            retries=3,
            progress_every=0,
            transport=httpx.MockTransport(handler),
        )
    )
    traces = [t for _, t in rows]
    assert sum(t.parse_ok for t in traces) == 2
    assert all(t.skipped and t.error == lj.OFFLINE_SKIP for t in traces[3:])
    s = lj.summarize(traces)
    assert s["skipped_offline"] >= 7 and s["failed"] <= 1
    assert calls["n"] <= 2 + 4  # berhenti setelah 4 galat koneksi berturut-turut, tidak menembak 8 item lagi
