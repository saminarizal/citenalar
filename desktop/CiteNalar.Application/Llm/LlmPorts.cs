using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Llm;

/// <summary>Port: LLM lokal lewat AI Engine (Ollama di komputer ini; tidak ada server LLM luar).</summary>
public interface ILlmClient
{
    Task<LlmStatusDto> StatusAsync(CancellationToken ct = default);
    Task<ParaphraseResultDto> BenchmarkAsync(LlmBenchmarkRequestDto request, CancellationToken ct = default);
}

/// <summary>Ringkasan hasil uji dalam teks biasa, untuk disalin dan dibagikan.</summary>
public static class LlmBenchmarkText
{
    public static string Summary(ParaphraseResultDto r, string device)
    {
        ArgumentNullException.ThrowIfNull(r);
        var ci = System.Globalization.CultureInfo.InvariantCulture;
        string S(int ms) => (ms / 1000.0).ToString("0.0", ci) + " s";
        var lines = new List<string>
        {
            $"CiteNalar uji LLM lokal — {device}",
            $"Model: {r.Model} ({r.Lang}); pemeriksa: {string.Join(", ", r.Checks.Select(kv => $"{kv.Key}={kv.Value}"))}",
            $"Kecepatan: {r.TokensPerS?.ToString("0.0", ci) ?? "?"} token/s; {r.Llm.OutputTokens} token keluaran, {r.Llm.PromptTokens} token prompt",
            $"Waktu: LLM {S(r.TimingsMs.GetValueOrDefault("llm"))} (memuat model {S(r.Llm.LoadMs)}), pemeriksaan {S(r.TimingsMs.GetValueOrDefault("checks"))}, total {S(r.TimingsMs.GetValueOrDefault("total"))}",
            $"Kalimat: {r.Accepted} lolos, {r.Rejected} ditolak; percobaan LLM: {r.Attempts}",
        };
        lines.AddRange(r.Notes.Where(n => n.Contains("percobaan", StringComparison.OrdinalIgnoreCase)).Select(n => $"Catatan: {n}"));
        foreach (var s in r.Sentences)
        {
            var scores = s.Entail is { } e ? $" entail={e.ToString("0.00", ci)} salin={s.CopyOverlap?.ToString("0.00", ci)}" : "";
            lines.Add($"- [{s.Status}] {s.Text} ← {string.Join(",", s.Claimed)}{scores}");
        }
        return string.Join('\n', lines);
    }
}
