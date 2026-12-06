using CiteNalar.Application.Verification;

namespace CiteNalar.Application.Recommendation;

/// <summary>Satu klaim dari hasil verifikasi yang tersimpan, untuk dicarikan sitasi pendukung.</summary>
public sealed record ClaimItem(
    string Key,
    Guid JobId,
    Guid? DocumentId,
    string? DocumentName,
    string CitationId,
    string? Marker,
    string Claim,
    string Status,
    string? ReferenceText);

/// <summary>
/// Klaim dari hasil verifikasi terakhir tiap dokumen (hanya membaca app.db). Kalimat yang sama dalam satu
/// dokumen (beberapa sitasi di satu kalimat) digabung; status yang paling perlu ditinjau yang dipakai.
/// Catatan: ekstraksi hanya menemukan kalimat yang memiliki sitasi, jadi kalimat tanpa sitasi belum tersedia.
/// </summary>
public static class ClaimSource
{
    private static readonly string[] Severity =
    [
        "suspected_fabricated", "invalid_metadata", "contradictory", "irrelevant_citation", "unsupported",
        "unverified", "insufficient_evidence", "error", "supported",
    ];

    public static int Rank(string status)
    {
        var i = Array.IndexOf(Severity, status);
        return i < 0 ? Severity.Length : i;
    }

    public static IReadOnlyList<ClaimItem> Build(IEnumerable<LatestJobResults> jobs, IReadOnlyDictionary<Guid, string> documentNames)
    {
        ArgumentNullException.ThrowIfNull(jobs);
        ArgumentNullException.ThrowIfNull(documentNames);
        var best = new Dictionary<(Guid?, string), ClaimItem>();
        var order = new List<(Guid?, string)>();
        foreach (var (job, results) in jobs)
        {
            var doc = job.DocumentId is { } d && documentNames.TryGetValue(d, out var n) ? n : null;
            foreach (var r in results)
            {
                var claim = r.ClaimText;
                if (string.IsNullOrWhiteSpace(claim))
                {
                    claim = VerificationService.ParseResult(r)?.Result?.Claim ?? "";
                }
                claim = claim.Trim();
                if (claim.Length < 10)
                {
                    continue;
                }
                var key = (job.DocumentId, Normalize(claim));
                var item = new ClaimItem(r.Id.ToString("N"), job.Id, job.DocumentId, doc, r.CitationId, r.Marker, claim,
                    r.FinalStatus, r.ReferenceText);
                if (!best.TryGetValue(key, out var cur))
                {
                    best[key] = item;
                    order.Add(key);
                }
                else if (Rank(item.Status) < Rank(cur.Status))
                {
                    best[key] = item;
                }
            }
        }
        return order.Select(k => best[k]).ToList();
    }

    private static string Normalize(string s) =>
        string.Join(' ', s.ToLowerInvariant().Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
}
