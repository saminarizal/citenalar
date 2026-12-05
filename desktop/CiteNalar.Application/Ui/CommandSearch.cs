using System.Globalization;
using System.Text;

namespace CiteNalar.Application.Ui;

/// <summary>Satu entri command palette (Ctrl/⌘ K). Tindakan dijalankan oleh lapisan UI lewat <see cref="Id"/>.</summary>
public sealed record CommandItem(string Id, string Group, string Title, string? Subtitle = null, string? Keywords = null);

/// <summary>
/// Pencarian command palette: setiap kata kueri harus muncul (tanpa peka huruf besar & diakritik) di judul,
/// subjudul, atau kata kunci. Urutan: awal judul &gt; awal kata di judul &gt; di dalam judul &gt; lainnya;
/// urutan asli dipertahankan untuk skor sama sehingga hasil stabil.
/// </summary>
public static class CommandSearch
{
    public static string Normalize(string text)
    {
        var decomposed = text.Normalize(NormalizationForm.FormD);
        var sb = new StringBuilder(decomposed.Length);
        foreach (var ch in decomposed)
        {
            if (CharUnicodeInfo.GetUnicodeCategory(ch) != UnicodeCategory.NonSpacingMark)
            {
                sb.Append(char.ToLowerInvariant(ch));
            }
        }
        return sb.ToString().Normalize(NormalizationForm.FormC);
    }

    /// <returns>-1 bila tidak cocok; makin besar makin relevan.</returns>
    public static int Score(CommandItem item, string query)
    {
        ArgumentNullException.ThrowIfNull(item);
        var tokens = Normalize(query ?? "").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        if (tokens.Length == 0) { return 0; }
        var title = Normalize(item.Title);
        var rest = Normalize($"{item.Subtitle} {item.Keywords} {item.Group}");
        var score = 0;
        foreach (var t in tokens)
        {
            if (title.StartsWith(t, StringComparison.Ordinal)) { score += 30; }
            else if (title.Contains(' ' + t, StringComparison.Ordinal)) { score += 20; }
            else if (title.Contains(t, StringComparison.Ordinal)) { score += 10; }
            else if (rest.Contains(t, StringComparison.Ordinal)) { score += 3; }
            else { return -1; }
        }
        return score;
    }

    public static IReadOnlyList<CommandItem> Filter(IEnumerable<CommandItem> items, string? query, int max = 50)
    {
        ArgumentNullException.ThrowIfNull(items);
        return items
            .Select((item, index) => (item, index, score: Score(item, query ?? "")))
            .Where(x => x.score >= 0)
            .OrderByDescending(x => x.score)
            .ThenBy(x => x.index)
            .Take(max)
            .Select(x => x.item)
            .ToList();
    }
}
