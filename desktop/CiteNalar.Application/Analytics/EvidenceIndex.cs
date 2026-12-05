using System.Globalization;
using System.Text;
using CiteNalar.Application.Verification;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Analytics;

/// <summary>Satu potongan bukti yang diambil saat verifikasi, lengkap dengan sitasi asalnya.</summary>
public sealed record EvidenceRow(
    string Key,
    Guid JobId,
    Guid ProjectId,
    string? DocumentName,
    string CitationId,
    string? Marker,
    string Claim,
    string? ReferenceText,
    string FinalStatus,
    int Rank,
    string Text,
    string SourceType,
    string? Provider,
    string? Doi,
    string? Url,
    double Bm25,
    double? Dense,
    double Rrf,
    NliScoresDto? Nli,
    int EvidenceCount);

/// <summary>
/// Indeks bukti dari hasil verifikasi yang tersimpan (job terakhir per dokumen). Hanya membaca app.db;
/// tidak mengambil ulang apa pun dari internet.
/// </summary>
public static class EvidenceIndex
{
    public static IReadOnlyList<EvidenceRow> Build(IEnumerable<LatestJobResults> jobs, IReadOnlyDictionary<Guid, string> documentNames)
    {
        ArgumentNullException.ThrowIfNull(jobs);
        ArgumentNullException.ThrowIfNull(documentNames);
        var rows = new List<EvidenceRow>();
        foreach (var (job, results) in jobs)
        {
            var doc = job.DocumentId is { } d && documentNames.TryGetValue(d, out var n) ? n : null;
            foreach (var r in results)
            {
                var item = VerificationService.ParseResult(r);
                if (item?.Result is not { } res) { continue; }
                for (var i = 0; i < res.Evidence.Count; i++)
                {
                    var ev = res.Evidence[i];
                    var nli = res.Nli is { } nl && ev.Rank - 1 >= 0 && ev.Rank - 1 < nl.PerChunk.Count ? nl.PerChunk[ev.Rank - 1] : null;
                    rows.Add(new EvidenceRow($"{r.Id:N}-{ev.Rank}", job.Id, job.ProjectId, doc, r.CitationId, r.Marker,
                        string.IsNullOrEmpty(r.ClaimText) ? res.Claim : r.ClaimText, r.ReferenceText, r.FinalStatus, ev.Rank,
                        ev.Chunk.Text, ev.Chunk.SourceType, ev.Chunk.SourceProvider, ev.Chunk.Doi, ev.Chunk.Url,
                        ev.Bm25, ev.Dense, ev.Rrf, nli, res.Evidence.Count));
                }
            }
        }
        return rows;
    }
}

/// <summary>Menandai kata pada teks bukti yang juga muncul di klaim (bantuan membaca, bukan penilaian).</summary>
public static class TermHighlighter
{
    private static readonly HashSet<string> Stop = new(StringComparer.Ordinal)
    {
        "yang", "dengan", "untuk", "dalam", "pada", "dari", "atau", "dan", "adalah", "dapat", "lebih", "juga", "tidak", "akan",
        "this", "that", "with", "from", "were", "have", "been", "which", "their", "these", "than", "into", "also", "such",
    };

    public sealed record Segment(string Text, bool Hit);

    private static string Fold(string s)
    {
        var sb = new StringBuilder(s.Length);
        foreach (var ch in s.Normalize(NormalizationForm.FormD))
        {
            if (CharUnicodeInfo.GetUnicodeCategory(ch) != UnicodeCategory.NonSpacingMark) { sb.Append(char.ToLowerInvariant(ch)); }
        }
        return sb.ToString();
    }

    private static IEnumerable<(int Start, int Length)> Words(string text)
    {
        var i = 0;
        while (i < text.Length)
        {
            while (i < text.Length && !char.IsLetterOrDigit(text[i])) { i++; }
            var start = i;
            while (i < text.Length && (char.IsLetterOrDigit(text[i]) || text[i] == '-')) { i++; }
            if (i > start) { yield return (start, i - start); }
        }
    }

    public static IReadOnlyList<string> Terms(string query) =>
        Words(query).Select(w => Fold(query.Substring(w.Start, w.Length)))
            .Where(w => w.Length >= 4 && !Stop.Contains(w)).Distinct().ToList();

    private static bool Same(string a, string b) =>
        a == b || (a.Length >= 5 && b.Length >= 5 && string.CompareOrdinal(a, 0, b, 0, 5) == 0);

    public static IReadOnlyList<Segment> Segments(string text, string query)
    {
        ArgumentNullException.ThrowIfNull(text);
        var terms = Terms(query ?? "");
        var output = new List<Segment>();
        var pos = 0;
        foreach (var (start, length) in Words(text))
        {
            var word = Fold(text.Substring(start, length));
            if (!terms.Any(t => Same(t, word))) { continue; }
            if (start > pos) { output.Add(new Segment(text[pos..start], false)); }
            output.Add(new Segment(text.Substring(start, length), true));
            pos = start + length;
        }
        if (pos < text.Length) { output.Add(new Segment(text[pos..], false)); }
        return output;
    }
}
