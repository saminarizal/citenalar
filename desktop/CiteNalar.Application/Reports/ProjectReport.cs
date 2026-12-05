using System.Globalization;
using System.Text.Json;
using CiteNalar.Application.Dashboard;
using CiteNalar.Application.Verification;
using CiteNalar.Shared.Engine;

namespace CiteNalar.Application.Reports;

public sealed record ReportOptions(
    Guid ProjectId,
    IReadOnlyCollection<Guid> JobIds,
    string Lang = "id",
    bool Summary = true,
    bool Distribution = true,
    bool NeedsReview = true,
    bool Details = false,
    bool Methodology = true,
    bool ProviderLog = false);

public sealed record ReportEvidence(int Rank, string Text, string Source);

public sealed record ReportCitation(
    string Document,
    string? Marker,
    string Claim,
    string? Reference,
    string Status,
    string Explanation,
    double? Confidence,
    bool Calibrated,
    IReadOnlyList<ReportEvidence> Evidence,
    IReadOnlyList<ProviderAttemptDto> Attempts);

public sealed record ReportDocument(string Name, DateTimeOffset VerifiedAt, string Method, string PipelineVersion, int Citations);

public sealed record ReportModel(
    string ProjectTitle,
    DateTimeOffset GeneratedAt,
    ReportOptions Options,
    IReadOnlyList<ReportDocument> Documents,
    IReadOnlyDictionary<string, int> Counts,
    IReadOnlyList<ReportCitation> Citations,
    IReadOnlyDictionary<string, string> Models,
    IReadOnlyList<string> ThresholdProfiles)
{
    public int Total => Counts.Values.Sum();
    public int Supported => Counts.GetValueOrDefault("supported");
    public int NeedsReview => Counts.Where(kv => DashboardService.NeedsReview.Contains(kv.Key)).Sum(kv => kv.Value);
    public int Abstained => Counts.Where(kv => DashboardService.Abstentions.Contains(kv.Key)).Sum(kv => kv.Value);
}

/// <summary>
/// Laporan verifikasi tingkat proyek (menu Laporan riset). Semua kalimat berasal dari template dan angka yang
/// tersimpan; tidak ada teks yang dibangkitkan model bahasa.
/// </summary>
public sealed class ProjectReportService(IWorkspaceStore store, TimeProvider? clock = null)
{
    private readonly TimeProvider _clock = clock ?? TimeProvider.System;

    public async Task<ReportModel> BuildAsync(ReportOptions options, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(options);
        var project = (await store.ListProjectsAsync(ct).ConfigureAwait(false)).FirstOrDefault(p => p.Id == options.ProjectId)
            ?? throw new InvalidOperationException("Proyek tidak ditemukan.");
        var docNames = (await store.ListAllDocumentsAsync(ct).ConfigureAwait(false)).ToDictionary(d => d.Id, d => d.FileName);
        var latest = (await store.ListLatestJobResultsAsync(options.ProjectId, ct).ConfigureAwait(false))
            .Where(l => options.JobIds.Contains(l.Job.Id)).ToList();

        var documents = new List<ReportDocument>();
        var citations = new List<ReportCitation>();
        var models = new SortedDictionary<string, string>(StringComparer.Ordinal);
        var profiles = new SortedSet<string>(StringComparer.Ordinal);
        foreach (var (job, results) in latest)
        {
            var name = job.DocumentId is { } d && docNames.TryGetValue(d, out var n) ? n : "—";
            documents.Add(new ReportDocument(name, job.FinishedAt ?? job.StartedAt, job.Method, job.PipelineVersion, results.Count));
            try
            {
                foreach (var kv in JsonSerializer.Deserialize(job.ModelsJson, VerificationJsonContext.Default.DictionaryStringString) ?? [])
                {
                    models[kv.Key] = kv.Value;
                }
            }
            catch (JsonException) { /* model tidak tercatat */ }
            foreach (var r in results)
            {
                var res = VerificationService.ParseResult(r)?.Result;
                if (res is not null)
                {
                    profiles.Add(res.Decision.Thresholds.Provisional ? $"{res.Decision.Thresholds.Profile} (sementara)" : res.Decision.Thresholds.Profile);
                }
                citations.Add(new ReportCitation(name, r.Marker, string.IsNullOrEmpty(r.ClaimText) ? res?.Claim ?? "" : r.ClaimText,
                    r.ReferenceText, r.FinalStatus, res?.Explanation.Text ?? r.Explanation, res?.Decision.Confidence ?? r.Confidence,
                    res?.Decision.Calibrated ?? false,
                    res?.Evidence.Select(e => new ReportEvidence(e.Rank, e.Chunk.Text,
                        string.Join(" · ", new[] { e.Chunk.SourceType, e.Chunk.SourceProvider }.Where(x => !string.IsNullOrEmpty(x))))).ToList() ?? [],
                    res?.Metadata.Attempts ?? []));
            }
        }

        var counts = citations.GroupBy(c => c.Status).ToDictionary(g => g.Key, g => g.Count());
        return new ReportModel(project.Title, _clock.GetLocalNow(), options, documents, counts, citations, models, profiles.ToList());
    }
}

/// <summary>Teks tetap untuk laporan (id/en).</summary>
public static class ReportText
{
    public static string Status(string s, string lang) => lang == "en"
        ? s switch
        {
            "supported" => "Supported", "unsupported" => "Unsupported", "contradictory" => "Contradictory",
            "invalid_metadata" => "Invalid metadata", "irrelevant_citation" => "Irrelevant citation",
            "suspected_fabricated" => "Suspected fabricated", "unverified" => "Unverified",
            "insufficient_evidence" => "Insufficient evidence", "error" => "Processing error", _ => s,
        }
        : s switch
        {
            "supported" => "Didukung", "unsupported" => "Tidak didukung", "contradictory" => "Bertentangan",
            "invalid_metadata" => "Metadata tidak valid", "irrelevant_citation" => "Sitasi tidak relevan",
            "suspected_fabricated" => "Diduga fabrikasi", "unverified" => "Tidak terverifikasi",
            "insufficient_evidence" => "Bukti tidak cukup", "error" => "Gagal diproses", _ => s,
        };

    public static readonly string[] Order =
    [
        "supported", "unsupported", "contradictory", "invalid_metadata", "irrelevant_citation",
        "suspected_fabricated", "unverified", "insufficient_evidence", "error",
    ];

    public static string T(string lang, string id, string en) => lang == "en" ? en : id;

    public static string Title(ReportModel m) => T(m.Options.Lang, $"Laporan verifikasi sitasi — {m.ProjectTitle}", $"Citation verification report — {m.ProjectTitle}");

    public static string Summary(ReportModel m)
    {
        var c = CultureInfo.InvariantCulture;
        return m.Options.Lang == "en"
            ? string.Format(c, "Of {0} citations in {1} document(s), {2} are supported by the evidence found, {3} need review, and {4} could not be assessed (abstained). Abstention means the accessible evidence was not sufficient to judge; it does not mean the citation is wrong.",
                m.Total, m.Documents.Count, m.Supported, m.NeedsReview, m.Abstained)
            : string.Format(c, "Dari {0} sitasi di {1} dokumen, {2} didukung oleh bukti yang ditemukan, {3} perlu ditinjau, dan {4} tidak dapat dinilai (abstain). Abstain berarti bukti yang dapat diakses tidak cukup untuk menilai, bukan berarti sitasi tersebut salah.",
                m.Total, m.Documents.Count, m.Supported, m.NeedsReview, m.Abstained);
    }

    public static string Date(DateTimeOffset d, string lang) =>
        d.ToString("d MMMM yyyy HH.mm", CultureInfo.GetCultureInfo(lang == "en" ? "en-GB" : "id-ID"));

    public static IEnumerable<ReportCitation> ReviewList(ReportModel m) =>
        m.Citations.Where(c => DashboardService.NeedsReview.Contains(c.Status))
            .OrderBy(c => Array.IndexOf(Order, c.Status) switch { 5 => 0, 2 => 1, 3 => 2, 1 => 3, _ => 4 })
            .ThenBy(c => c.Document, StringComparer.Ordinal);
}
