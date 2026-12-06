using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Llm;

/// <summary>Port: LLM lokal lewat AI Engine (Ollama di komputer ini; tidak ada server LLM luar).</summary>
public interface ILlmClient
{
    Task<LlmStatusDto> StatusAsync(CancellationToken ct = default);
    Task<ParaphraseResultDto> BenchmarkAsync(LlmBenchmarkRequestDto request, CancellationToken ct = default);
    Task<ParaphraseResultDto> ParaphraseAsync(ParaphraseRequestDto request, CancellationToken ct = default);
}

/// <summary>Menyusun permintaan paragraf dari kandidat rekomendasi, dan paragraf akhir dari hasil pemeriksaan.</summary>
public static class ParagraphBuilder
{
    public const int MaxSources = 5;
    public const int MaxSentencesPerSource = 3;

    /// <summary>Kandidat yang boleh dipakai: sudah dinilai, punya kalimat bukti, dan tidak ditarik.</summary>
    public static bool CanUse(RecommendCandidateDto c)
    {
        ArgumentNullException.ThrowIfNull(c);
        return c.Assessed && c.Evidence.Count > 0 && !c.Record.IsRetracted;
    }

    /// <summary>Sitasi pendek gaya APA dari metadata: "Santos, 2019", "Santos &amp; Lee, 2019", "Santos et al., 2019".</summary>
    public static string ShortCitation(UnifiedRecordDto r)
    {
        ArgumentNullException.ThrowIfNull(r);
        var names = r.Authors.Select(Family).Where(n => n.Length > 0).ToList();
        var who = names.Count switch
        {
            0 => Truncate(r.Title ?? "Tanpa judul", 40),
            1 => names[0],
            2 => $"{names[0]} & {names[1]}",
            _ => $"{names[0]} et al.",
        };
        return $"{who}, {r.Year?.ToString(System.Globalization.CultureInfo.InvariantCulture) ?? "t.t."}";
    }

    /// <summary>Kalimat bukti terbaik (dukungan tertinggi) per kandidat; sitasi kembar diberi akhiran a, b, …</summary>
    public static IReadOnlyList<ParaSourceDto> Sources(IEnumerable<RecommendCandidateDto> picked)
    {
        ArgumentNullException.ThrowIfNull(picked);
        var list = picked.Where(CanUse).Take(MaxSources).ToList();
        var cites = list.Select(c => ShortCitation(c.Record)).ToList();
        foreach (var dup in cites.GroupBy(x => x).Where(g => g.Count() > 1).Select(g => g.Key).ToList())
        {
            var n = 0;
            for (var i = 0; i < cites.Count; i++)
            {
                if (cites[i] == dup) { cites[i] = dup + (char)('a' + n++); }
            }
        }
        return list.Select((c, i) => new ParaSourceDto(
            c.Record.ClusterId,
            cites[i],
            c.Evidence.OrderByDescending(e => e.Entail ?? 0).Select(e => e.Text.Trim()).Where(t => t.Length > 0)
                .Distinct().Take(MaxSentencesPerSource).ToList())).ToList();
    }

    /// <summary>Paragraf akhir: kalimat yang didukung, ditambah kalimat sintesis yang dipilih penulis.</summary>
    public static string Compose(ParaphraseResultDto r, IReadOnlySet<int> includedSynthesis)
    {
        ArgumentNullException.ThrowIfNull(r);
        ArgumentNullException.ThrowIfNull(includedSynthesis);
        return string.Join(' ', r.Sentences
            .Where(s => s.Status == "supported" || (s.Status == "synthesis" && includedSynthesis.Contains(s.Index)))
            .Select(s => s.CitedText));
    }

    private static string Family(AuthorDto a)
    {
        if (!string.IsNullOrWhiteSpace(a.Family)) { return a.Family.Trim(); }
        var n = (a.Name ?? "").Trim();
        if (n.Contains(',', StringComparison.Ordinal)) { return n.Split(',')[0].Trim(); }
        var parts = n.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        return parts.Length == 0 ? "" : parts[^1];
    }

    private static string Truncate(string s, int n) => s.Length <= n ? s : s[..n].TrimEnd() + "…";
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
