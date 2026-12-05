using CiteNalar.Application.Library;
using CiteNalar.Domain.Library;

namespace CiteNalar.Application.Analytics;

public sealed record KeyCount(string Key, int Count);

public sealed record MostCited(Guid Id, string Title, int? Year, int Citations, double? PerYear);

public sealed record Bibliometrics(
    int Total,
    int WithYear,
    int? FirstYear,
    int? LastYear,
    int? MedianYear,
    IReadOnlyList<KeyCount> PerYear,
    IReadOnlyList<KeyCount> Venues,
    IReadOnlyList<KeyCount> Authors,
    IReadOnlyList<KeyCount> Sources,
    int OpenAccess,
    int OpenAccessKnown,
    string CitationProvider,
    int WithCitationData,
    int TotalCitations,
    int HIndex,
    int GIndex,
    int I10Index,
    IReadOnlyList<MostCited> MostCited,
    IReadOnlyList<string> CitationProviders);

/// <summary>
/// Bibliometrik pustaka proyek. Jumlah sitasi dan indeks memakai SATU sumber pilihan pengguna; publikasi tanpa
/// data di sumber itu tidak dihitung (jumlahnya dilaporkan). Tidak pernah menjumlahkan sitasi lintas sumber.
/// </summary>
public static class BibliometricsCalculator
{
    public static int HIndex(IEnumerable<int> citations)
    {
        var sorted = citations.OrderByDescending(c => c).ToList();
        var h = 0;
        while (h < sorted.Count && sorted[h] >= h + 1) { h++; }
        return h;
    }

    public static int GIndex(IEnumerable<int> citations)
    {
        var sorted = citations.OrderByDescending(c => c).ToList();
        long sum = 0;
        var g = 0;
        for (var i = 0; i < sorted.Count; i++)
        {
            sum += sorted[i];
            if (sum >= (long)(i + 1) * (i + 1)) { g = i + 1; }
        }
        return g;
    }

    public static Bibliometrics Compute(IReadOnlyList<LibraryItem> items, string? provider, int referenceYear)
    {
        ArgumentNullException.ThrowIfNull(items);
        var providers = items.SelectMany(LibraryService.CitationCounts).Select(c => c.Provider).Distinct().Order(StringComparer.Ordinal).ToList();
        var chosen = provider is not null && providers.Contains(provider) ? provider : providers.FirstOrDefault() ?? "";
        var years = items.Where(i => i.Year is not null).Select(i => i.Year!.Value).Order().ToList();
        var cites = items.Select(i => (Item: i, Count: LibraryService.CitationCounts(i).FirstOrDefault(c => c.Provider == chosen)?.Count))
            .Where(x => x.Count is not null).Select(x => (x.Item, Count: x.Count!.Value)).ToList();

        static List<KeyCount> Top(IEnumerable<string> keys, int n) =>
            keys.Where(k => !string.IsNullOrWhiteSpace(k)).GroupBy(k => k.Trim(), StringComparer.OrdinalIgnoreCase)
                .Select(g => new KeyCount(g.First().Trim(), g.Count())).OrderByDescending(k => k.Count).ThenBy(k => k.Key, StringComparer.Ordinal).Take(n).ToList();

        return new Bibliometrics(
            Total: items.Count,
            WithYear: years.Count,
            FirstYear: years.Count > 0 ? years[0] : null,
            LastYear: years.Count > 0 ? years[^1] : null,
            MedianYear: years.Count > 0 ? years[(years.Count - 1) / 2] : null,
            PerYear: years.GroupBy(y => y).OrderBy(g => g.Key).Select(g => new KeyCount(g.Key.ToString(System.Globalization.CultureInfo.InvariantCulture), g.Count())).ToList(),
            Venues: Top(items.Select(i => i.Venue ?? ""), 8),
            Authors: Top(items.SelectMany(LibraryService.Authors), 8),
            Sources: Top(items.SelectMany(LibraryService.Sources), 10),
            OpenAccess: items.Count(i => i.IsOpenAccess == true),
            OpenAccessKnown: items.Count(i => i.IsOpenAccess is not null),
            CitationProvider: chosen,
            WithCitationData: cites.Count,
            TotalCitations: cites.Sum(c => c.Count),
            HIndex: HIndex(cites.Select(c => c.Count)),
            GIndex: GIndex(cites.Select(c => c.Count)),
            I10Index: cites.Count(c => c.Count >= 10),
            MostCited: cites.OrderByDescending(c => c.Count).Take(10)
                .Select(c => new MostCited(c.Item.Id, c.Item.Title, c.Item.Year, c.Count,
                    c.Item.Year is { } y && referenceYear >= y ? Math.Round((double)c.Count / (referenceYear - y + 1), 1) : null)).ToList(),
            CitationProviders: providers);
    }
}
