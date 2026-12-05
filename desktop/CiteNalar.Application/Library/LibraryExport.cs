using System.Globalization;
using System.Text;
using System.Text.Json;
using CiteNalar.Domain.Library;

namespace CiteNalar.Application.Library;

/// <summary>Ekspor pustaka ke BibTeX, RIS, dan CSL-JSON (dibaca Zotero, Mendeley, EndNote, LaTeX, Pandoc).</summary>
public static class LibraryExport
{
    private static string BibType(string? t) => t switch
    {
        "journal-article" or "article" => "article",
        "proceedings-article" or "conference" => "inproceedings",
        "book" or "monograph" => "book",
        "book-chapter" => "incollection",
        "dissertation" => "phdthesis",
        _ => "misc",
    };

    private static string RisType(string? t) => t switch
    {
        "journal-article" or "article" => "JOUR",
        "proceedings-article" or "conference" => "CPAPER",
        "book" or "monograph" => "BOOK",
        "book-chapter" => "CHAP",
        "dissertation" => "THES",
        _ => "GEN",
    };

    /// <summary>Kunci sitasi stabil: nama belakang penulis pertama + tahun + kata pertama judul; diberi akhiran bila bentrok.</summary>
    public static IReadOnlyDictionary<Guid, string> CiteKeys(IEnumerable<LibraryItem> items)
    {
        ArgumentNullException.ThrowIfNull(items);
        var used = new Dictionary<string, int>(StringComparer.Ordinal);
        var keys = new Dictionary<Guid, string>();
        foreach (var i in items)
        {
            var first = LibraryService.Authors(i).FirstOrDefault() ?? "anon";
            var last = first.Contains(',', StringComparison.Ordinal) ? first.Split(',')[0] : first.Split(' ', StringSplitOptions.RemoveEmptyEntries).LastOrDefault() ?? "anon";
            var word = LibraryService.NormalizeTitle(i.Title).Split(' ').FirstOrDefault(w => w.Length > 3) ?? "item";
            var baseKey = Ascii(last).ToLowerInvariant() + (i.Year?.ToString(CultureInfo.InvariantCulture) ?? "nd") + Ascii(word);
            if (baseKey.Length == 0) { baseKey = "item"; }
            var n = used.GetValueOrDefault(baseKey);
            used[baseKey] = n + 1;
            keys[i.Id] = n == 0 ? baseKey : baseKey + (char)('a' + Math.Min(n - 1, 25));
        }
        return keys;
    }

    private static string Ascii(string s)
    {
        var sb = new StringBuilder();
        foreach (var ch in s.Normalize(NormalizationForm.FormD))
        {
            if (ch < 128 && char.IsLetterOrDigit(ch)) { sb.Append(ch); }
        }
        return sb.ToString();
    }

    private static string Bib(string s) => s.Replace("\\", "\\\\", StringComparison.Ordinal).Replace("{", "\\{", StringComparison.Ordinal)
        .Replace("}", "\\}", StringComparison.Ordinal).Replace("&", "\\&", StringComparison.Ordinal).Replace("%", "\\%", StringComparison.Ordinal);

    public static string BibTeX(IReadOnlyList<LibraryItem> items)
    {
        ArgumentNullException.ThrowIfNull(items);
        var keys = CiteKeys(items);
        var sb = new StringBuilder();
        foreach (var i in items)
        {
            sb.Append(CultureInfo.InvariantCulture, $"@{BibType(i.DocumentType)}{{{keys[i.Id]},\n");
            void F(string name, string? value)
            {
                if (!string.IsNullOrWhiteSpace(value)) { sb.Append(CultureInfo.InvariantCulture, $"  {name} = {{{Bib(value)}}},\n"); }
            }
            F("title", i.Title);
            F("author", string.Join(" and ", LibraryService.Authors(i)));
            F("year", i.Year?.ToString(CultureInfo.InvariantCulture));
            F(BibType(i.DocumentType) == "inproceedings" ? "booktitle" : "journal", i.Venue);
            F("doi", i.Doi);
            F("url", i.OaUrl);
            F("note", i.Note);
            sb.Append("}\n\n");
        }
        return sb.ToString();
    }

    public static string Ris(IReadOnlyList<LibraryItem> items)
    {
        ArgumentNullException.ThrowIfNull(items);
        var sb = new StringBuilder();
        foreach (var i in items)
        {
            void F(string tag, string? value)
            {
                if (!string.IsNullOrWhiteSpace(value)) { sb.Append(tag).Append("  - ").Append(value.Replace('\n', ' ')).Append("\r\n"); }
            }
            F("TY", RisType(i.DocumentType));
            F("TI", i.Title);
            foreach (var a in LibraryService.Authors(i)) { F("AU", a); }
            F("PY", i.Year?.ToString(CultureInfo.InvariantCulture));
            F("JO", i.Venue);
            F("DO", i.Doi);
            F("UR", i.OaUrl);
            F("AB", i.Abstract);
            F("N1", i.Note);
            foreach (var t in LibraryService.Tags(i)) { F("KW", t); }
            sb.Append("ER  - \r\n\r\n");
        }
        return sb.ToString();
    }

    public static string CslJson(IReadOnlyList<LibraryItem> items)
    {
        ArgumentNullException.ThrowIfNull(items);
        var keys = CiteKeys(items);
        using var ms = new MemoryStream();
        using (var w = new Utf8JsonWriter(ms, new JsonWriterOptions { Indented = true }))
        {
            w.WriteStartArray();
            foreach (var i in items)
            {
                w.WriteStartObject();
                w.WriteString("id", keys[i.Id]);
                w.WriteString("type", BibType(i.DocumentType) switch
                {
                    "article" => "article-journal", "inproceedings" => "paper-conference", "book" => "book",
                    "incollection" => "chapter", "phdthesis" => "thesis", _ => "document",
                });
                w.WriteString("title", i.Title);
                w.WriteStartArray("author");
                foreach (var a in LibraryService.Authors(i))
                {
                    w.WriteStartObject();
                    if (a.Contains(',', StringComparison.Ordinal))
                    {
                        var parts = a.Split(',', 2);
                        w.WriteString("family", parts[0].Trim());
                        w.WriteString("given", parts[1].Trim());
                    }
                    else { w.WriteString("literal", a); }
                    w.WriteEndObject();
                }
                w.WriteEndArray();
                if (i.Year is { } y)
                {
                    w.WriteStartObject("issued");
                    w.WriteStartArray("date-parts");
                    w.WriteStartArray();
                    w.WriteNumberValue(y);
                    w.WriteEndArray();
                    w.WriteEndArray();
                    w.WriteEndObject();
                }
                if (i.Venue is { } v) { w.WriteString("container-title", v); }
                if (i.Doi is { } d) { w.WriteString("DOI", d); }
                if (i.OaUrl is { } u) { w.WriteString("URL", u); }
                if (i.Abstract is { } ab) { w.WriteString("abstract", ab); }
                w.WriteEndObject();
            }
            w.WriteEndArray();
        }
        return Encoding.UTF8.GetString(ms.ToArray());
    }

    /// <summary>Sitasi APA 7 sederhana untuk disalin (penulis, tahun, judul, venue, DOI).</summary>
    public static string Apa(LibraryItem i)
    {
        ArgumentNullException.ThrowIfNull(i);
        var authors = LibraryService.Authors(i);
        var who = authors.Count switch
        {
            0 => "",
            1 => authors[0],
            2 => $"{authors[0]}, & {authors[1]}",
            _ => authors.Count <= 20 ? string.Join(", ", authors.Take(authors.Count - 1)) + ", & " + authors[^1] : string.Join(", ", authors.Take(19)) + ", … " + authors[^1],
        };
        var sb = new StringBuilder();
        if (who.Length > 0) { sb.Append(who).Append(' '); }
        sb.Append('(').Append(i.Year?.ToString(CultureInfo.InvariantCulture) ?? "n.d.").Append("). ").Append(i.Title.TrimEnd('.')).Append('.');
        if (!string.IsNullOrWhiteSpace(i.Venue)) { sb.Append(' ').Append(i.Venue).Append('.'); }
        if (i.Doi is { } d) { sb.Append(" https://doi.org/").Append(d); }
        return sb.ToString();
    }
}
