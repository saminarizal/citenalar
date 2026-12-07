using CiteNalar.Application.Search;
using CiteNalar.Application.Verification;
using CiteNalar.Domain.Projects;

namespace CiteNalar.Application.Dashboard;

/// <summary>
/// Ringkasan Dashboard dari app.db saja (docs/27 §3). Tidak ada angka perkiraan: setiap nilai dihitung dari
/// rekaman nyata; data yang belum dicatat aplikasi (mis. jumlah publikasi) memang tidak ada di sini.
/// </summary>
public sealed class DashboardService(IWorkspaceStore store, ISearchHistoryStore searches)
{
    /// <summary>Status yang meminta tindakan pengguna (bukan didukung, bukan abstain).</summary>
    public static readonly IReadOnlySet<string> NeedsReview = new HashSet<string>(StringComparer.Ordinal)
    {
        "unsupported", "contradictory", "invalid_metadata", "irrelevant_citation", "suspected_fabricated",
    };

    /// <summary>Sistem abstain — bukan tuduhan.</summary>
    public static readonly IReadOnlySet<string> Abstentions = new HashSet<string>(StringComparer.Ordinal)
    {
        "unverified", "insufficient_evidence",
    };

    public async Task<DashboardSnapshot> GetAsync(int recentProjects = 5, int activityItems = 8, CancellationToken ct = default)
    {
        var projects = await store.ListProjectsAsync(ct).ConfigureAwait(false);
        var documents = await store.ListAllDocumentsAsync(ct).ConfigureAwait(false);
        var jobs = await store.ListAllJobsAsync(ct).ConfigureAwait(false);
        var statuses = await store.CountLatestResultsByStatusAsync(ct).ConfigureAwait(false);
        var saved = await searches.ListAsync(ct).ConfigureAwait(false);

        var active = projects.Where(p => p.Status == ResearchProjectStatus.Active).ToList();
        var docsByProject = documents.ToLookup(d => d.ProjectId);
        var jobsByProject = jobs.ToLookup(j => j.ProjectId);

        var recent = active
            .Select(p =>
            {
                var pj = jobsByProject[p.Id].ToList(); // sudah urut terbaru dulu
                var last = pj.FirstOrDefault();
                var lastActivity = new[]
                {
                    p.UpdatedAt,
                    docsByProject[p.Id].Select(d => d.CreatedAt).DefaultIfEmpty(p.CreatedAt).Max(),
                    last?.FinishedAt ?? last?.StartedAt ?? p.CreatedAt,
                }.Max();
                return new ProjectSummary(p.Id, p.Title, docsByProject[p.Id].Count(), pj.Count,
                    last?.Status, last?.Done, last?.Total, lastActivity);
            })
            .OrderByDescending(s => s.LastActivity)
            .Take(recentProjects)
            .ToList();

        var titles = projects.ToDictionary(p => p.Id, p => p.Title);
        var docNames = documents.ToDictionary(d => d.Id, d => d.FileName);
        var events = new List<ActivityEvent>();
        events.AddRange(projects.Select(p => new ActivityEvent(p.CreatedAt, ActivityKind.ProjectCreated,
            $"Proyek dibuat: {p.Title}", null, "projects")));
        events.AddRange(documents.Select(d => new ActivityEvent(d.CreatedAt, ActivityKind.DocumentImported,
            $"Dokumen diimpor: {d.FileName}", titles.GetValueOrDefault(d.ProjectId), $"verify?document={d.Id}")));
        foreach (var j in jobs)
        {
            var doc = j.DocumentId is { } did ? docNames.GetValueOrDefault(did) : null;
            var where = doc ?? titles.GetValueOrDefault(j.ProjectId);
            if (j.FinishedAt is { } fin)
            {
                events.Add(new ActivityEvent(fin, ActivityKind.VerificationFinished,
                    $"Verifikasi {JobStateLabel(j.Status)}: {j.Done}/{j.Total} sitasi", where, $"verify/history?job={j.Id}"));
            }
            else
            {
                events.Add(new ActivityEvent(j.StartedAt, ActivityKind.VerificationStarted,
                    $"Verifikasi dimulai ({j.Method})", where, "verify/history"));
            }
        }
        events.AddRange(saved.Where(s => s.LastRunAt is not null).Select(s => new ActivityEvent(s.LastRunAt!.Value,
            ActivityKind.SearchRun, $"Pencarian dijalankan: {s.Name}", s.RunCount > 1 ? $"{s.RunCount}× dijalankan" : null, "history")));

        var total = statuses.Values.Sum();
        return new DashboardSnapshot(
            ActiveProjects: active.Count,
            Documents: documents.Count,
            Jobs: jobs.Count,
            RunningJobs: jobs.Count(j => j.FinishedAt is null),
            SavedSearches: saved.Count,
            StatusCounts: statuses,
            VerifiedCitations: total,
            NeedsReviewCount: statuses.Where(kv => NeedsReview.Contains(kv.Key)).Sum(kv => kv.Value),
            AbstainedCount: statuses.Where(kv => Abstentions.Contains(kv.Key)).Sum(kv => kv.Value),
            SuspectedFabricated: statuses.GetValueOrDefault("suspected_fabricated"),
            RecentProjects: recent,
            Activity: events.OrderByDescending(e => e.At).Take(activityItems).ToList());
    }

    /// <summary>Log aktivitas lengkap (tanpa batas jumlah) untuk halaman Log aktivitas.</summary>
    public async Task<IReadOnlyList<ActivityEvent>> GetActivityAsync(CancellationToken ct = default) =>
        (await GetAsync(recentProjects: 0, activityItems: int.MaxValue, ct).ConfigureAwait(false)).Activity;

    public static string JobStateLabel(string state) => state switch
    {
        "completed" => "selesai",
        "failed" => "gagal",
        "cancelled" => "dibatalkan",
        "running" => "berjalan",
        _ => state,
    };
}

public sealed record DashboardSnapshot(
    int ActiveProjects,
    int Documents,
    int Jobs,
    int RunningJobs,
    int SavedSearches,
    IReadOnlyDictionary<string, int> StatusCounts,
    int VerifiedCitations,
    int NeedsReviewCount,
    int AbstainedCount,
    int SuspectedFabricated,
    IReadOnlyList<ProjectSummary> RecentProjects,
    IReadOnlyList<ActivityEvent> Activity);

public sealed record ProjectSummary(Guid Id, string Title, int Documents, int Jobs, string? LastJobStatus, int? LastJobDone,
    int? LastJobTotal, DateTimeOffset LastActivity);

public enum ActivityKind { ProjectCreated, DocumentImported, VerificationStarted, VerificationFinished, SearchRun }

public sealed record ActivityEvent(DateTimeOffset At, ActivityKind Kind, string Title, string? Detail, string? Href);
