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

    /// <summary>Paragraf akhir: kalimat yang didukung, ditambah kalimat sintesis yang dipilih penulis. Bila engine
    /// menerjemahkan (paragraf bahasa Indonesia), terjemahan yang dipakai; yang diperiksa tetap kalimat bahasa Inggrisnya.</summary>
    public static string Compose(ParaphraseResultDto r, IReadOnlySet<int> includedSynthesis)
    {
        ArgumentNullException.ThrowIfNull(r);
        ArgumentNullException.ThrowIfNull(includedSynthesis);
        return string.Join(' ', r.Sentences
            .Where(s => s.Status == "supported" || (s.Status == "synthesis" && includedSynthesis.Contains(s.Index)))
            .Select(s => Shown(r, s)));
    }

    /// <summary>Kalimat yang ditampilkan: terjemahan bila ada, selain itu kalimat yang diperiksa.</summary>
    public static string Shown(ParaphraseResultDto r, SentenceCheckDto s)
    {
        ArgumentNullException.ThrowIfNull(r);
        ArgumentNullException.ThrowIfNull(s);
        return r.Translated && !string.IsNullOrWhiteSpace(s.CitedTranslation) ? s.CitedTranslation : s.CitedText;
    }

    /// <summary>Kandidat terpilih yang tidak berstatus Didukung: kalimat buktinya tidak menyatakan klaim, sehingga
    /// kalimat paragraf dari sumber ini kemungkinan besar ditolak.</summary>
    public static int WeakPicks(IEnumerable<RecommendCandidateDto> picked)
    {
        ArgumentNullException.ThrowIfNull(picked);
        return picked.Count(c => c.Status != "supported");
    }

    /// <summary>Peringatan sebelum membuat paragraf bila ada kandidat terpilih yang belum berstatus Didukung.
    /// Kalimatnya tetap bisa lolos (benar menurut isi sumber), tetapi tidak menopang klaim penulis.</summary>
    public static string WeakPickText(int weak, int picked) =>
        weak >= picked
            ? $"{(picked == 1 ? "Kandidat" : $"Semua {picked} kandidat")} yang Anda pilih belum berstatus Didukung. Paragraf tetap bisa dibuat dan diperiksa, tetapi isinya menjelaskan apa yang dinyatakan sumber, belum tentu menopang klaim Anda. Untuk menopang klaim, pilih kandidat berstatus Didukung."
            : $"{weak} dari {picked} kandidat yang Anda pilih belum berstatus Didukung. Kalimat dari sumber itu menjelaskan isi sumbernya, belum tentu menopang klaim Anda.";

    /// <summary>
    /// Paragraf kutipan tanpa AI: kalimat bukti terbaik setiap sumber sebagai kutipan langsung dengan sitasinya.
    /// Selalu sesuai sumber karena isinya kutipan; dipakai bila tidak ada parafrase yang lolos.
    /// </summary>
    public static string QuoteParagraph(IEnumerable<ParaSourceDto> sources)
    {
        ArgumentNullException.ThrowIfNull(sources);
        return string.Join(' ', sources
            .Where(s => s.Sentences.Count > 0)
            .Select(s => $"\u201C{s.Sentences[0].Trim().TrimEnd('.')}\u201D ({s.Citation})."));
    }

    /// <summary>
    /// Penjelasan dan langkah berikutnya bila tidak ada kalimat yang lolos, berdasarkan hasil engine dan status
    /// kandidat yang dipilih. Kosong bila ada kalimat yang lolos.
    /// </summary>
    public static IReadOnlyList<string> Diagnose(ParaphraseResultDto r, IReadOnlyCollection<string>? pickedStatuses)
    {
        ArgumentNullException.ThrowIfNull(r);
        if (r.Accepted > 0) { return []; }
        var hints = new List<string>();
        if (r.Sentences.Count == 0)
        {
            hints.Add("Model tidak menulis kalimat apa pun. Coba lagi, atau pakai model yang lebih besar (`ollama pull qwen2.5:7b`) lalu pilih di Model AI.");
            return hints;
        }
        var weak = pickedStatuses?.Count(s => s != "supported") ?? 0;
        if (weak > 0)
        {
            hints.Add($"{weak} dari {pickedStatuses!.Count} sumber yang dipilih belum berstatus Didukung, jadi kalimat buktinya membahas hal yang berbeda dari klaim Anda. Coba pilih kandidat berstatus Didukung, atau sempitkan klaim lalu cari lagi.");
        }
        if (r.Sentences.Any(s => s.Status == "synthesis"))
        {
            hints.Add("Ada kalimat Sintesis: gabungan sumbernya mendukung, tetapi tidak satu sumber pun sendirian. Centang \"Sertakan di paragraf\" bila Anda setuju, atau tulis sebagai argumen Anda sendiri.");
        }
        if (r.Sentences.Any(s => s.Status == "too_close"))
        {
            hints.Add("Ada kalimat yang terlalu mirip sumber: lebih tepat dijadikan kutipan langsung (lihat paragraf kutipan).");
        }
        if (r.Sentences.Any(s => s.Status is "not_supported" or "no_source" or "unknown_source"))
        {
            hints.Add(r.RejectedFirstRound > 0
                ? "Sumber yang dipilih tidak menyatakan isi kalimat buatan LLM, bahkan setelah ditulis ulang satu kali. Pakai paragraf kutipan di bawah, atau tulis sendiri dari kalimat buktinya."
                : "Sumber yang dipilih tidak menyatakan isi kalimat buatan LLM. Pakai paragraf kutipan di bawah, atau tulis sendiri dari kalimat buktinya.");
        }
        return hints;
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
            $"Kalimat: {r.Accepted} lolos, {r.Rejected} ditolak; percobaan LLM: {r.Attempts}; ditulis ulang: {r.RejectedFirstRound} (lolos {r.Repaired})",
            $"Bahasa: {r.Lang}; diperiksa dalam {r.CheckedLang}{(r.Translated ? ", lalu diterjemahkan" : "")}; waktu perbaikan {S(r.TimingsMs.GetValueOrDefault("repair"))}, terjemahan {S(r.TimingsMs.GetValueOrDefault("translate"))}",
        };
        lines.AddRange(r.Notes.Where(n => n.Contains("percobaan", StringComparison.OrdinalIgnoreCase)).Select(n => $"Catatan: {n}"));
        foreach (var s in r.Sentences)
        {
            var scores = s.Entail is { } e ? $" entail={e.ToString("0.00", ci)} salin={s.CopyOverlap?.ToString("0.00", ci)}" : "";
            lines.Add($"- [{s.Status}{(s.Repaired ? ", ditulis ulang" : "")}] {s.Text} ← {string.Join(",", s.Claimed)}{scores}");
            if (s.Translation is { } t) { lines.Add($"  ID: {t}"); }
        }
        return string.Join('\n', lines);
    }
}
