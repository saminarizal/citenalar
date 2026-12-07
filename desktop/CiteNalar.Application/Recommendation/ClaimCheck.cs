using System.Text.RegularExpressions;

namespace CiteNalar.Application.Recommendation;

/// <summary>Satu butir cek klaim: <see cref="Ok"/> = sudah baik; selain itu saran perbaikan.</summary>
public sealed record ClaimHint(string Key, bool Ok, string Title, string Detail);

/// <summary>
/// Cek cepat (heuristik, tanpa AI) apakah sebuah klaim mudah dicarikan sitasi pendukungnya: panjang wajar, satu
/// gagasan, tanpa kata mutlak, dan kueri bahasa Inggris untuk klaim berbahasa Indonesia. Hanya saran untuk penulis,
/// tidak memengaruhi pencarian maupun penilaian.
/// </summary>
public static partial class ClaimCheck
{
    public const int MaxWords = 45;
    public const int MinWords = 6;

    public static IReadOnlyList<ClaimHint> Check(string? claim, string? query)
    {
        var text = (claim ?? "").Trim();
        if (text.Length == 0) { return []; }
        var hints = new List<ClaimHint>(4);
        var words = Words().Matches(text).Count;

        hints.Add(words switch
        {
            > MaxWords => new("length", false, $"Panjang ({words} kata)",
                "Satu abstrak jarang mendukung klaim sepanjang ini. Ambil bagian yang paling perlu sitasi."),
            < MinWords => new("length", false, $"Terlalu pendek ({words} kata)",
                "Tulis sebagai pernyataan lengkap: apa berpengaruh pada apa, atau apa yang dilaporkan."),
            _ => new("length", true, $"Panjang wajar ({words} kata)", "Mudah dicocokkan dengan kalimat abstrak."),
        });

        var joins = Joins().Matches(text).Select(m => m.Value.Trim().ToLowerInvariant()).Distinct().ToList();
        var ands = AndWords().Matches(text).Count;
        hints.Add(joins.Count > 0 || ands >= 2
            ? new("ideas", false, "Mungkin lebih dari satu gagasan",
                (joins.Count > 0 ? $"Ada penyambung “{string.Join("”, “", joins)}”. " : "") +
                "Pecah menjadi beberapa klaim dan cari sitasi untuk masing-masing.")
            : new("ideas", true, "Satu gagasan", "Satu sumber bisa mendukungnya sepenuhnya."));

        var abs = Absolute().Matches(text).Select(m => m.Value.ToLowerInvariant()).Distinct().ToList();
        hints.Add(abs.Count > 0
            ? new("absolute", false, $"Kata mutlak: “{string.Join("”, “", abs)}”",
                "Sumber jarang menyatakannya sekuat ini. Pertimbangkan “dapat”, “cenderung”, atau “beberapa studi”.")
            : new("absolute", true, "Tanpa kata mutlak", "Klaim yang hati-hati lebih mudah didukung."));

        if (LooksIndonesian(text))
        {
            var hasQuery = !string.IsNullOrWhiteSpace(query) && !LooksIndonesian(query!);
            hints.Add(hasQuery
                ? new("lang", true, "Kueri bahasa Inggris terisi", "Pencarian memakai istilah yang dipakai di literatur.")
                : new("lang", false, "Klaim berbahasa Indonesia",
                    "Isi kueri dengan istilah bahasa Inggris; sebagian besar abstrak berbahasa Inggris."));
        }
        return hints;
    }

    /// <summary>Kira-kira berbahasa Indonesia: setidaknya tiga kata fungsi khas bahasa Indonesia.</summary>
    public static bool LooksIndonesian(string text) =>
        IdWords().Matches(text ?? "").Select(m => m.Value.ToLowerInvariant()).Distinct().Count() >= 3;

    [GeneratedRegex(@"[\p{L}\p{N}][\p{L}\p{N}'\-]*")]
    private static partial Regex Words();

    // penyambung yang biasanya menandai klausa kedua
    [GeneratedRegex(@"(?i)\b(then|moreover|furthermore|in addition|kemudian|lalu|selanjutnya|selain itu)\b|;")]
    private static partial Regex Joins();

    [GeneratedRegex(@"(?i)\b(and|dan|serta)\b")]
    private static partial Regex AndWords();

    [GeneratedRegex(@"(?i)\b(always|never|all|every|prove[sn]?|proved|guarantee[sd]?|undoubtedly|selalu|tidak pernah|semua|setiap|pasti|membuktikan|terbukti|menjamin)\b")]
    private static partial Regex Absolute();

    [GeneratedRegex(@"(?i)\b(yang|dan|dengan|untuk|dari|pada|adalah|ini|dalam|tersebut|dapat|oleh|sebagai)\b")]
    private static partial Regex IdWords();
}
