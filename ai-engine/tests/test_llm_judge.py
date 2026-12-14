"""Baseline LLM M4/M5 (Lab, D7): parsing, pencatatan model, galat — tanpa jaringan (MockTransport)."""

from __future__ import annotations

import asyncio
import json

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
