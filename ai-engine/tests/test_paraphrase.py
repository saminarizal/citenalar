"""Parafrase berjejak dengan Ollama tiruan dan model pemeriksa tiruan (deterministik, tanpa jaringan/torch).
Bentuk API Ollama mengikuti docs/api.md resmi; teks sumber sintetis."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.application import create_app
from app.config.settings import EngineSettings
from app.core.security import new_session_token
from app.generation import OllamaClient, OllamaError
from app.nli import NLIScores
from app.paraphrase import (
    BENCHMARK,
    ParaphraseRequest,
    SourceIn,
    check_sentences,
    cite,
    copy_overlap,
    number_sources,
    paraphrase,
    strip_llm_citations,
)

from .test_pipeline import FakeEmbedder


class RuleNLI:
    """Entail kecuali kalimat hasil memakai kata yang melampaui sumber ('prove', 'always', 'all')."""

    tag = "rule-nli@0"

    def predict(self, premises: list[str], hypothesis: str, batch_size: int = 8) -> list[NLIScores]:
        bad = any(w in hypothesis.lower().split() for w in ("prove", "proves", "always", "all"))
        s = (
            NLIScores(entail=0.1, neutral=0.8, contradict=0.1)
            if bad
            else NLIScores(entail=0.9, neutral=0.08, contradict=0.02)
        )
        return [s for _ in premises]


class Models:
    def embedder(self, _: str | None = None) -> FakeEmbedder:
        return FakeEmbedder()

    def nli(self, _: str | None = None) -> RuleNLI:
        return RuleNLI()


LLM_OUT = {
    "sentences": [
        {
            "text": "Emotionally intense videos held audiences for longer than neutral ones [1].",
            "sources": ["S2"],
        },
        {
            "text": "Sensational headlines increased initial clicks but did not increase viewing time.",
            "sources": ["s3"],
        },
        {"text": "This proves that emotion always drives engagement (Contoh A, 2023).", "sources": ["S2"]},
        {"text": "Storytelling helps every reader.", "sources": ["S9"]},
        {"text": "Recall improved a little.", "sources": []},
    ]
}


def ollama(out: dict[str, Any] | None = None, status: int = 200, fail: bool = False) -> httpx.MockTransport:
    def handler(req: httpx.Request) -> httpx.Response:
        if fail:
            raise httpx.ConnectError("refused", request=req)
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.13.0"})
        if req.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "qwen2.5:3b",
                            "size": 1929912432,
                            "details": {"parameter_size": "3.1B", "quantization_level": "Q4_K_M"},
                        }
                    ]
                },
            )
        if req.url.path == "/api/chat":
            body = json.loads(req.content)
            assert body["stream"] is False and body["format"]["required"] == ["sentences"]
            assert (
                body["options"]["temperature"] == 0
                and "S1 [Contoh A, 2023]:" in body["messages"][1]["content"]
            )
            if status != 200:
                return httpx.Response(status, json={"error": f"model '{body['model']}' not found"})
            return httpx.Response(
                200,
                json={
                    "message": {"role": "assistant", "content": json.dumps(out or LLM_OUT)},
                    "done": True,
                    "total_duration": 42_000_000_000,
                    "load_duration": 3_000_000_000,
                    "prompt_eval_count": 300,
                    "prompt_eval_duration": 9_000_000_000,
                    "eval_count": 150,
                    "eval_duration": 30_000_000_000,
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    return httpx.MockTransport(handler)


def test_only_loopback_ollama_is_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="komputer ini"):
        OllamaClient("http://10.0.0.5:11434")
    monkeypatch.setenv("CITENALAR_OLLAMA_URL", "https://llm.example.com")
    with pytest.raises(ValueError):
        OllamaClient()
    monkeypatch.setenv("CITENALAR_OLLAMA_URL", "http://localhost:11500")
    assert OllamaClient().url == "http://localhost:11500"


def test_helpers() -> None:
    assert strip_llm_citations("A rises [1]. B (S1, S2) falls (Dai & Wang, 2023).") == "A rises. B falls."
    assert cite("Attention rose.", ["Contoh A, 2023", "Contoh B, 2021", "Contoh A, 2023"]) == (
        "Attention rose (Contoh A, 2023; Contoh B, 2021)."
    )
    src = "Sensational headlines increased initial clicks but did not increase viewing time."
    assert copy_overlap(src, [src]) == 1.0
    assert (
        copy_overlap("Eye-catching titles drew more first clicks, yet people did not watch longer.", [src])
        == 0.0
    )
    ev = number_sources(BENCHMARK.sources)
    assert [e.id for e in ev] == ["S1", "S2", "S3", "S4", "S5"] and ev[3].citation == "Contoh B, 2021"


def test_each_sentence_is_checked_against_the_sources_it_names() -> None:
    ev = number_sources(BENCHMARK.sources)
    checks = check_sentences(LLM_OUT["sentences"], ev, FakeEmbedder(), RuleNLI())  # type: ignore[arg-type]
    st = [(c.status, c.claimed) for c in checks]
    assert st == [
        ("supported", ["S2"]),
        ("too_close", ["S3"]),
        ("not_supported", ["S2"]),
        ("unknown_source", ["S9"]),
        ("no_source", []),
    ]
    assert checks[0].text.endswith("neutral ones.") and "[1]" not in checks[0].text
    assert checks[0].cited_text.endswith("(Contoh A, 2023).")
    assert checks[0].evidence[0].text.startswith("Videos with strongly positive")
    assert "(Contoh A, 2023)" not in checks[2].text  # sitasi buatan LLM dibuang
    assert checks[1].copy_overlap == 1.0


async def test_paraphrase_keeps_only_supported_sentences_and_reports_speed() -> None:
    async with OllamaClient("http://127.0.0.1:11434", ollama()) as c:
        res = await paraphrase(BENCHMARK, Models(), c)
    assert res.accepted == 1 and res.rejected == 4
    assert (
        res.paragraph
        == "Emotionally intense videos held audiences for longer than neutral ones (Contoh A, 2023)."
    )
    assert res.llm.output_tokens == 150 and res.tokens_per_s == 5.0 and res.llm.total_ms == 42_000
    assert res.checks == {"embedding": "fake-embedder@0", "nli": "rule-nli@0"}
    assert any("draf buatan AI" in n for n in res.notes)
    res_id = await paraphrase(
        BENCHMARK.model_copy(update={"lang": "id"}), Models(), OllamaClient(transport=ollama())
    )
    assert any("berbahasa Inggris" in n for n in res_id.notes)


async def test_bad_json_and_errors() -> None:
    def bad(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "not json"}, "done": True})

    async with OllamaClient(transport=httpx.MockTransport(bad)) as c:
        with pytest.raises(OllamaError) as e:
            await paraphrase(BENCHMARK, Models(), c)
    assert e.value.kind == "bad_output"
    async with OllamaClient(transport=ollama(fail=True)) as c:
        with pytest.raises(OllamaError) as e:
            await c.version()
    assert e.value.kind == "unavailable" and "Ollama" in e.value.message


def test_request_limits() -> None:
    many = [SourceIn(source_id=f"s{i}", citation="X, 2020", sentences=["a."] * 20) for i in range(3)]
    with pytest.raises(ValueError):
        ParaphraseRequest(sources=many)


def _app(tmp_path: Path, transport: httpx.MockTransport) -> tuple[TestClient, dict[str, str]]:
    token = new_session_token()
    app = create_app(EngineSettings(data_dir=tmp_path), token, ["127.0.0.1"])
    app.state.ollama_transport = transport
    app.state.models = Models()
    return TestClient(app, base_url="http://127.0.0.1"), {"Authorization": f"Bearer {token}"}


def test_api_status_benchmark_and_errors(tmp_path: Path) -> None:
    client, h = _app(tmp_path, ollama())
    with client as c:
        st = c.get("/v1/llm/status", headers=h).json()
        assert st["available"] and st["version"] == "0.13.0" and st["models"][0]["parameter_size"] == "3.1B"
        r = c.post("/v1/llm/benchmark", json={"model": "qwen2.5:3b"}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["accepted"] == 1 and r.json()["tokens_per_s"] == 5.0
        body = {"sources": [s.model_dump() for s in BENCHMARK.sources], "max_sentences": 3}
        assert c.post("/v1/paraphrase", json=body, headers=h).status_code == 200
        assert c.get("/v1/llm/status").status_code == 401
    client, h = _app(tmp_path, ollama(status=404))
    with client as c:
        r = c.post("/v1/llm/benchmark", json={"model": "tidak-ada"}, headers=h)
        assert r.status_code == 404 and "ollama pull" in r.json()["error"]["message"]
    client, h = _app(tmp_path, ollama(fail=True))
    with client as c:
        assert c.get("/v1/llm/status", headers=h).json()["available"] is False
        assert c.post("/v1/llm/benchmark", json={}, headers=h).status_code == 503


def sequence_ollama(outputs: list[dict[str, Any]], seen: list[dict[str, Any]]) -> httpx.MockTransport:
    """Ollama tiruan yang menjawab berurutan; mencatat body permintaan."""

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        seen.append(body)
        out = outputs[min(len(seen) - 1, len(outputs) - 1)]
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps(out)},
                "done": True,
                "total_duration": 5_000_000_000,
                "load_duration": 0,
                "prompt_eval_count": 285,
                "prompt_eval_duration": 400_000_000,
                "eval_count": 16,
                "eval_duration": 4_200_000_000,
            },
        )

    return httpx.MockTransport(handler)


async def test_empty_answer_is_retried_once_and_schema_requires_sentences() -> None:
    # Hasil nyata di T470 (6 Des 2026): qwen2.5:3b menjawab {"sentences": []} → 0 kalimat.
    seen: list[dict[str, Any]] = []
    good = {"sentences": [LLM_OUT["sentences"][0]]}
    async with OllamaClient(transport=sequence_ollama([{"sentences": []}, good], seen)) as c:
        res = await paraphrase(BENCHMARK, Models(), c)
    assert res.attempts == 2 and res.accepted == 1
    assert res.llm.output_tokens == 32 and res.llm.prompt_tokens == 570  # dua percobaan dijumlahkan
    assert any("percobaan kedua" in n for n in res.notes)
    sch = seen[0]["format"]["properties"]["sentences"]
    assert sch["minItems"] == 2 and sch["maxItems"] == BENCHMARK.max_sentences
    assert sch["items"]["properties"]["sources"]["minItems"] == 1
    assert '{"sentences": [{"text":' in seen[0]["messages"][1]["content"]
    assert "no usable sentences" in seen[1]["messages"][1]["content"]
    assert seen[1]["options"]["seed"] == 14


async def test_still_empty_after_retry_explains_next_step() -> None:
    seen: list[dict[str, Any]] = []
    async with OllamaClient(
        transport=sequence_ollama([{"sentences": [{"text": "  ", "sources": []}]}], seen)
    ) as c:
        res = await paraphrase(BENCHMARK, Models(), c)
    assert len(seen) == 2 and res.attempts == 2 and res.sentences == []
    assert any("qwen2.5:7b" in n for n in res.notes)


def test_first_person_from_the_source_authors_is_flagged() -> None:
    # Keluaran nyata qwen2.5:3b di T470 (6 Des 2026) menyalin "we analyzed" dari abstrak.
    ev = number_sources(BENCHMARK.sources)
    out = [
        {
            "text": "Using regression models of viewing time, we analyzed 1,200 short news videos and found that "
            "videos with strongly positive or negative emotional tone kept viewers engaged for longer periods "
            "compared to neutral videos.",
            "sources": ["S1", "S2"],
        }
    ]
    c = check_sentences(out, ev, FakeEmbedder(), RuleNLI())[0]  # type: ignore[arg-type]
    assert c.status == "supported" and c.copy_overlap == 0.2903
    assert any("orang ketiga" in n for n in c.notes)
    assert "third person" in __import__("app.paraphrase", fromlist=["SYSTEM"]).SYSTEM


class SynthNLI:
    """Kalimat 'Therefore …' hanya didukung oleh GABUNGAN S2+S3, tidak oleh salah satunya (kasus nyata T470)."""

    tag = "synth-nli@0"

    def predict(self, premises: list[str], hypothesis: str, batch_size: int = 8) -> list[NLIScores]:
        out = []
        for p in premises:
            joint = "emotional tone" in p and "Sensational" in p
            ok = joint or not hypothesis.startswith("Therefore")
            out.append(
                NLIScores(entail=0.98, neutral=0.01, contradict=0.01)
                if ok
                else NLIScores(entail=0.2, neutral=0.7, contradict=0.1)
            )
        return out


def test_conclusion_drawn_across_sources_is_synthesis_not_supported() -> None:
    ev = number_sources(BENCHMARK.sources)
    out = [
        {
            "text": "One study found that emotionally intense videos were watched for longer than neutral ones.",
            "sources": ["S1", "S2"],
        },
        {
            "text": "Therefore, emotional intensity appears to be more effective in maintaining viewer engagement than sensationalism.",
            "sources": ["S2", "S3"],
        },
    ]
    a, b = check_sentences(out, ev, FakeEmbedder(), SynthNLI())  # type: ignore[arg-type]
    assert a.status == "supported" and a.single_entail == 0.98
    assert b.status == "synthesis" and b.entail == 0.98 and b.single_entail == 0.2
    assert any("argumen Anda sendiri" in n for n in b.notes)
    assert b.cited_text.endswith("(Contoh A, 2023).")
