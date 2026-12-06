using System.Text.Json;
using CiteNalar.Application.Llm;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Tests;

public sealed class LlmTests
{
    // Bentuk mengikuti ParaphraseResult engine (tests/test_paraphrase.py); teks sintetis.
    private const string Json = """
        {"model":"qwen2.5:3b","lang":"en","paragraph":"Emotionally intense videos held audiences longer (Contoh A, 2023).",
         "sentences":[
          {"index":0,"text":"Emotionally intense videos held audiences longer.","cited_text":"Emotionally intense videos held audiences longer (Contoh A, 2023).",
           "claimed":["S2"],"status":"supported","entail":0.9,"contradict":0.02,"copy_overlap":0.1,"best_match":"S2","best_match_score":0.7,
           "evidence":[{"id":"S2","source_id":"demo-a","citation":"Contoh A, 2023","text":"Videos with strong tone kept viewers longer."}],"notes":[]},
          {"index":1,"text":"Recall improved.","cited_text":"Recall improved.","claimed":[],"status":"no_source","evidence":[],
           "notes":["LLM tidak menyebut kalimat sumber untuk kalimat ini."]}],
         "accepted":1,"rejected":1,
         "llm":{"total_ms":42000,"load_ms":3000,"prompt_tokens":300,"prompt_ms":9000,"output_tokens":150,"output_ms":30000},
         "tokens_per_s":5.0,"checks":{"embedding":"e@1","nli":"n@1"},"thresholds":{"entail":0.5,"copy_overlap":0.6},
         "timings_ms":{"llm":42100,"checks":800,"total":42900},"notes":["Eksperimen.","Percobaan pertama tidak menghasilkan kalimat; hasil ini dari percobaan kedua."],"attempts":2}
        """;

    [Fact]
    public void Engine_result_deserializes_and_summary_is_shareable()
    {
        var r = JsonSerializer.Deserialize(Json, LlmJsonContext.Default.ParaphraseResultDto)!;
        Assert.Equal(2, r.Sentences.Count);
        Assert.Equal("S2", r.Sentences[0].Evidence[0].Id);
        Assert.Null(r.Sentences[1].Entail);

        var text = LlmBenchmarkText.Summary(r, "ThinkPad T470");
        Assert.Contains("ThinkPad T470", text);
        Assert.Contains("Kecepatan: 5.0 token/s; 150 token keluaran, 300 token prompt", text);
        Assert.Contains("LLM 42.1 s (memuat model 3.0 s), pemeriksaan 0.8 s, total 42.9 s", text);
        Assert.Contains("- [supported] Emotionally intense videos held audiences longer. ← S2 entail=0.90 salin=0.10", text);
        Assert.Contains("- [no_source] Recall improved. ← ", text);
        Assert.Contains("Kalimat: 1 lolos, 1 ditolak; percobaan LLM: 2", text);
        Assert.Contains("Catatan: Percobaan pertama tidak menghasilkan kalimat", text);
    }

    [Fact]
    public void Status_without_ollama_deserializes()
    {
        var s = JsonSerializer.Deserialize("""{"available":false,"url":"http://127.0.0.1:11434","models":[],"default_model":"qwen2.5:3b","message":"Ollama tidak berjalan"}""",
            LlmJsonContext.Default.LlmStatusDto)!;
        Assert.False(s.Available);
        Assert.Empty(s.Models);
        Assert.Equal("qwen2.5:3b", s.DefaultModel);
        var r = JsonSerializer.Deserialize(Json.Replace(",\"attempts\":2", ""), LlmJsonContext.Default.ParaphraseResultDto)!;
        Assert.Equal(1, r.Attempts); // engine lama tanpa field attempts
    }

    [Fact]
    public void Repair_and_translation_fields_deserialize_and_appear_in_the_summary()
    {
        var json = Json
            .Replace("\"notes\":[]},", "\"notes\":[],\"translation\":\"Video yang emosional ditonton lebih lama.\",\"cited_translation\":\"Video yang emosional ditonton lebih lama (Contoh A, 2023).\",\"repaired\":true},", StringComparison.Ordinal)
            .Replace("\"attempts\":2", "\"attempts\":1,\"checked_lang\":\"en\",\"rejected_first_round\":2,\"repaired\":1,\"translated\":true", StringComparison.Ordinal)
            .Replace("\"lang\":\"en\"", "\"lang\":\"id\"", StringComparison.Ordinal)
            .Replace("\"total\":42900", "\"repair\":20000,\"translate\":9000,\"total\":42900", StringComparison.Ordinal);
        var r = JsonSerializer.Deserialize(json, LlmJsonContext.Default.ParaphraseResultDto)!;
        Assert.True(r.Translated);
        Assert.Equal((2, 1, "en"), (r.RejectedFirstRound, r.Repaired, r.CheckedLang));
        Assert.True(r.Sentences[0].Repaired);
        Assert.Equal("Video yang emosional ditonton lebih lama (Contoh A, 2023).", ParagraphBuilder.Shown(r, r.Sentences[0]));

        var text = LlmBenchmarkText.Summary(r, "T470");
        Assert.Contains("ditulis ulang: 2 (lolos 1)", text);
        Assert.Contains("Bahasa: id; diperiksa dalam en, lalu diterjemahkan; waktu perbaikan 20.0 s, terjemahan 9.0 s", text);
        Assert.Contains("- [supported, ditulis ulang] Emotionally intense videos held audiences longer.", text);
        Assert.Contains("  ID: Video yang emosional ditonton lebih lama.", text);
    }
}
