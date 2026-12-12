using System.Globalization;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Verification;

/// <summary>Kunci cache dan saringan peringkat jurnal (kuartil Scopus dan SINTA).</summary>
public static class JournalRanks
{
    /// <summary>Nilai saringan: "Q1".."Q4", "S1".."S6", dan "none" (tidak ada kuartil maupun peringkat SINTA).</summary>
    public static readonly IReadOnlyList<string> FilterValues = ["Q1", "Q2", "Q3", "Q4", "S1", "S2", "S3", "S4", "S5", "S6", "none"];

    public static string KeyOf(UnifiedRecordDto r)
    {
        var issn = r.Issn.Select(Normalize).Where(i => i.Length == 8).Order(StringComparer.Ordinal).FirstOrDefault();
        return issn is not null ? "issn:" + issn : "venue:" + (r.Venue ?? "").Trim().ToLowerInvariant();
    }

    /// <summary>Cocok bila kuartil ATAU peringkat SINTA termasuk saringan (atau keduanya kosong dan "none" dipilih).</summary>
    public static bool Matches(JournalRankDto? rank, IReadOnlyCollection<string> filter)
    {
        if (filter.Count == 0)
        {
            return true;
        }
        // Jurnal yang tidak aktif lagi di Scopus tidak dihitung punya kuartil (kuartilnya kuartil lama).
        var q = rank?.Scopus?.CurrentQuartile;
        var s = rank?.Sinta is { Status: "found", Grade: { } g } ? "S" + g.ToString(CultureInfo.InvariantCulture) : null;
        return (q is not null && filter.Contains(q))
            || (s is not null && filter.Contains(s))
            || (q is null && s is null && filter.Contains("none"));
    }

    public static string Normalize(string issn) =>
        new string(issn.Where(c => char.IsDigit(c) || c is 'X' or 'x').ToArray()).ToUpperInvariant();
}
