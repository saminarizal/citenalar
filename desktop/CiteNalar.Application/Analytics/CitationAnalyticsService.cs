using System.Text.Json;
using CiteNalar.Application.Dashboard;
using CiteNalar.Application.Verification;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Analytics;

public sealed record DocumentStatus(Guid JobId, Guid? DocumentId, string Name, DateTimeOffset VerifiedAt, string Method,
    IReadOnlyDictionary<string, int> Counts, int Total);

public sealed record IssueCount(string Key, string Label, int Count);

public sealed record ProblemReference(string Reference, string? Doi, int Citations, string Status, IReadOnlyList<string> Documents);

public sealed record ProviderCoverage(string Provider, int Found, int NotFound, int Error, int Skipped)
{
    public int Answered => Found + NotFound;
}

public sealed record RerunDelta(string DocumentName, DateTimeOffset Before, DateTimeOffset After,
    IReadOnlyDictionary<string, int> BeforeCounts, IReadOnlyDictionary<string, int> AfterCounts);

public sealed record CitationAnalytics(
    IReadOnlyList<DocumentStatus> Documents,
    int Citations,
    int Supported,
    int NeedsReview,
    int Abstained,
    IReadOnlyList<IssueCount> Issues,
    IReadOnlyList<ProblemReference> ProblemReferences,
    IReadOnlyList<ProviderCoverage> Coverage,
    IReadOnlyList<RerunDelta> Reruns);

/// <summary>Analitik dari hasil verifikasi tersimpan: hasil terakhir tiap dokumen (docs/27, menu Analitik sitasi).</summary>
public sealed class CitationAnalyticsService(IWorkspaceStore store)
{
    private static readonly Dictionary<string, string> FieldLabels = new(StringComparer.Ordinal)
    {
        ["title"] = "Judul berbeda", ["authors"] = "Penulis berbeda", ["year"] = "Tahun berbeda",
        ["venue"] = "Venue berbeda", ["doi"] = "DOI berbeda",
    };

    private static readonly Dictionary<string, string> IndicatorLabels = new(StringComparer.Ordinal)
    {
        ["I1"] = "DOI tidak terdaftar di sumber yang menjawab", ["I2"] = "DOI milik karya lain",
        ["I3"] = "Judul tidak ditemukan", ["I6"] = "Nilai tidak mungkin (tahun/halaman)",
    };

    public static string IssueLabel(string key) =>
        FieldLabels.TryGetValue(key, out var f) ? f : IndicatorLabels.TryGetValue(key, out var i) ? i : key;

    public async Task<CitationAnalytics> GetAsync(Guid? projectId, CancellationToken ct = default)
    {
        var latest = await store.ListLatestJobResultsAsync(projectId, ct).ConfigureAwait(false);
        var docNames = (await store.ListAllDocumentsAsync(ct).ConfigureAwait(false)).ToDictionary(d => d.Id, d => d.FileName);
        string Name(Guid? id) => id is { } d && docNames.TryGetValue(d, out var n) ? n : "Tanpa dokumen";

        var documents = latest.Select(l => new DocumentStatus(l.Job.Id, l.Job.DocumentId, Name(l.Job.DocumentId),
                l.Job.FinishedAt ?? l.Job.StartedAt, l.Job.Method,
                l.Results.GroupBy(r => r.FinalStatus).ToDictionary(g => g.Key, g => g.Count()), l.Results.Count))
            .ToList();

        var issues = new Dictionary<string, int>(StringComparer.Ordinal);
        var coverage = new Dictionary<string, int[]>(StringComparer.Ordinal);
        var problems = new Dictionary<string, (string Label, string? Doi, int N, Dictionary<string, int> Statuses, HashSet<string> Docs)>();
        foreach (var l in latest)
        {
            var doc = Name(l.Job.DocumentId);
            foreach (var r in l.Results)
            {
                var res = VerificationService.ParseResult(r)?.Result;
                if (res is not null)
                {
                    foreach (var f in res.Metadata.Fields.Where(f => f.Status is "mismatch" or "minor"))
                    {
                        issues[f.Field] = issues.GetValueOrDefault(f.Field) + 1;
                    }
                    foreach (var ind in res.Metadata.Indicators)
                    {
                        issues[ind.Code] = issues.GetValueOrDefault(ind.Code) + 1;
                    }
                    foreach (var a in res.Metadata.Attempts)
                    {
                        if (!coverage.TryGetValue(a.Provider, out var c)) { coverage[a.Provider] = c = new int[4]; }
                        c[a.Outcome switch { "found" => 0, "not_found" => 1, "error" => 2, _ => 3 }]++;
                    }
                }
                if (!DashboardService.NeedsReview.Contains(r.FinalStatus)) { continue; }
                var doi = res?.Metadata.Matched?.Identifiers.Doi;
                var label = r.ReferenceText ?? res?.Metadata.Matched?.Title ?? r.CitationId;
                var key = Normalize(label);
                if (!problems.TryGetValue(key, out var p))
                {
                    p = (label, doi, 0, new Dictionary<string, int>(StringComparer.Ordinal), []);
                }
                p.N++;
                p.Statuses[r.FinalStatus] = p.Statuses.GetValueOrDefault(r.FinalStatus) + 1;
                p.Docs.Add(doc);
                problems[key] = p;
            }
        }

        var reruns = await RerunsAsync(projectId, Name, ct).ConfigureAwait(false);
        var all = documents.SelectMany(d => d.Counts).GroupBy(kv => kv.Key).ToDictionary(g => g.Key, g => g.Sum(kv => kv.Value));
        return new CitationAnalytics(
            documents,
            Citations: all.Values.Sum(),
            Supported: all.GetValueOrDefault("supported"),
            NeedsReview: all.Where(kv => DashboardService.NeedsReview.Contains(kv.Key)).Sum(kv => kv.Value),
            Abstained: all.Where(kv => DashboardService.Abstentions.Contains(kv.Key)).Sum(kv => kv.Value),
            Issues: issues.Select(kv => new IssueCount(kv.Key, IssueLabel(kv.Key), kv.Value)).OrderByDescending(i => i.Count).ThenBy(i => i.Key, StringComparer.Ordinal).ToList(),
            ProblemReferences: problems.Values
                .Select(p => new ProblemReference(p.Label, p.Doi, p.N, p.Statuses.OrderByDescending(kv => kv.Value).ThenBy(kv => kv.Key, StringComparer.Ordinal).First().Key,
                    p.Docs.Order(StringComparer.Ordinal).ToList()))
                .OrderByDescending(p => p.Citations).ThenBy(p => p.Reference, StringComparer.Ordinal).ToList(),
            Coverage: coverage.Select(kv => new ProviderCoverage(kv.Key, kv.Value[0], kv.Value[1], kv.Value[2], kv.Value[3]))
                .OrderByDescending(c => c.Found + c.NotFound).ToList(),
            Reruns: reruns);
    }

    /// <summary>Dua job selesai terakhir per dokumen, untuk melihat perubahan setelah verifikasi ulang.</summary>
    private async Task<IReadOnlyList<RerunDelta>> RerunsAsync(Guid? projectId, Func<Guid?, string> name, CancellationToken ct)
    {
        var jobs = (await store.ListAllJobsAsync(ct).ConfigureAwait(false))
            .Where(j => j.FinishedAt is not null && j.DocumentId is not null && j.Status is "completed" or "cancelled")
            .Where(j => projectId is null || j.ProjectId == projectId);
        var deltas = new List<RerunDelta>();
        foreach (var g in jobs.GroupBy(j => j.DocumentId))
        {
            var two = g.OrderByDescending(j => j.StartedAt).Take(2).ToList();
            if (two.Count < 2) { continue; }
            deltas.Add(new RerunDelta(name(g.Key), two[1].FinishedAt!.Value, two[0].FinishedAt!.Value, Counts(two[1].CountsJson), Counts(two[0].CountsJson)));
        }
        return deltas.OrderByDescending(d => d.After).ToList();
    }

    private static Dictionary<string, int> Counts(string json)
    {
        try { return JsonSerializer.Deserialize(json, VerificationJsonContext.Default.DictionaryStringInt32) ?? []; }
        catch (JsonException) { return []; }
    }

    private static string Normalize(string s) =>
        string.Join(' ', s.ToUpperInvariant().Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
}
