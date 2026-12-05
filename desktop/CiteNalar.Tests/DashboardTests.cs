using CiteNalar.Application.Dashboard;
using CiteNalar.Application.Ui;
using CiteNalar.Domain.Documents;
using CiteNalar.Domain.Projects;
using CiteNalar.Domain.Search;
using CiteNalar.Infrastructure.Persistence;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Tests;

public sealed class DashboardTests : IDisposable
{
    private readonly SqliteConnection _connection = new("Data Source=:memory:");
    private readonly SqliteWorkspaceStore _store;
    private readonly SqliteSearchHistoryStore _searches;
    private readonly DashboardService _dashboard;
    private static readonly DateTimeOffset T0 = new(2026, 12, 1, 8, 0, 0, TimeSpan.Zero);

    public DashboardTests()
    {
        _connection.Open();
        var factory = new Factory(_connection);
        _store = new SqliteWorkspaceStore(factory);
        _searches = new SqliteSearchHistoryStore(factory);
        _dashboard = new DashboardService(_store, _searches);
    }

    public void Dispose()
    {
        _store.Dispose();
        _searches.Dispose();
        _connection.Dispose();
    }

    private sealed class Factory(SqliteConnection c) : IDbContextFactory<AppDbContext>
    {
        public AppDbContext CreateDbContext() => new(new DbContextOptionsBuilder<AppDbContext>().UseSqlite(c).Options);
    }

    private async Task<VerificationJobRecord> FinishedJob(ResearchProject p, ProjectDocument? d, DateTimeOffset at, params string[] statuses)
    {
        var job = new VerificationJobRecord(p.Id, d?.Id, Guid.NewGuid().ToString("N"), "0.1", "M7", "{}", statuses.Length, at);
        await _store.AddJobAsync(job);
        await _store.AddResultsAsync(statuses.Select((s, i) =>
            new VerificationResultRecord(job.Id, $"c{i}", $"[{i}]", "klaim", "ref", s, null, false, "", "{}", at)).ToList());
        job.Finish("completed", statuses.Length, "{}", "{}", at.AddMinutes(1), null);
        await _store.UpdateJobAsync(job);
        return job;
    }

    [Fact]
    public async Task Empty_database_gives_zeros_not_placeholders()
    {
        var s = await _dashboard.GetAsync();
        Assert.Equal(0, s.ActiveProjects);
        Assert.Equal(0, s.VerifiedCitations);
        Assert.Empty(s.StatusCounts);
        Assert.Empty(s.RecentProjects);
        Assert.Empty(s.Activity);
    }

    [Fact]
    public async Task Rerun_of_same_document_counts_only_latest_job()
    {
        var p = new ResearchProject("Tesis", T0);
        await _store.AddProjectAsync(p);
        var d = new ProjectDocument(p.Id, "bab2.md", "documents/a.md", new string('a', 64), 10, "md", T0);
        await _store.AddDocumentAsync(d);

        await FinishedJob(p, d, T0.AddHours(1), "unverified", "unverified", "supported");
        await FinishedJob(p, d, T0.AddHours(2), "supported", "contradictory", "suspected_fabricated");
        await FinishedJob(p, null, T0.AddHours(3), "insufficient_evidence"); // tanpa dokumen: dihitung sendiri

        // job yang belum selesai tidak ikut distribusi
        await _store.AddJobAsync(new VerificationJobRecord(p.Id, d.Id, "running", "0.1", "M7", "{}", 5, T0.AddHours(4)));

        var s = await _dashboard.GetAsync();
        Assert.Equal(4, s.VerifiedCitations);
        Assert.Equal(1, s.StatusCounts["supported"]);
        Assert.Equal(1, s.StatusCounts["contradictory"]);
        Assert.False(s.StatusCounts.ContainsKey("unverified"));
        Assert.Equal(2, s.NeedsReviewCount);          // contradictory + suspected_fabricated
        Assert.Equal(1, s.AbstainedCount);            // insufficient_evidence
        Assert.Equal(1, s.SuspectedFabricated);
        Assert.Equal(4, s.Jobs);
        Assert.Equal(1, s.RunningJobs);

        var proj = Assert.Single(s.RecentProjects);
        Assert.Equal(1, proj.Documents);
        Assert.Equal(4, proj.Jobs);
        Assert.Equal("running", proj.LastJobStatus);
    }

    [Fact]
    public async Task Activity_is_derived_from_real_timestamps_newest_first()
    {
        var p = new ResearchProject("Tesis", T0);
        await _store.AddProjectAsync(p);
        var d = new ProjectDocument(p.Id, "bab2.md", "documents/a.md", new string('b', 64), 10, "md", T0.AddMinutes(5));
        await _store.AddDocumentAsync(d);
        await FinishedJob(p, d, T0.AddMinutes(10), "supported");
        var saved = new SavedSearch("retrieval augmented generation", "{}", "[]", T0);
        saved.MarkRun(T0.AddMinutes(30));
        await _searches.AddAsync(saved);

        var s = await _dashboard.GetAsync();
        Assert.Equal(
            [ActivityKind.SearchRun, ActivityKind.VerificationFinished, ActivityKind.DocumentImported, ActivityKind.ProjectCreated],
            s.Activity.Select(a => a.Kind));
        Assert.Equal("bab2.md", s.Activity[1].Detail);
    }

    [Fact]
    public async Task Orphaned_running_jobs_from_previous_session_are_closed_as_failed()
    {
        var p = new ResearchProject("Tesis", T0);
        await _store.AddProjectAsync(p);
        var old = new VerificationJobRecord(p.Id, null, "e1", "0.1", "M7", "{}", 10, T0);
        await _store.AddJobAsync(old);
        var current = new VerificationJobRecord(p.Id, null, "e2", "0.1", "M7", "{}", 10, T0.AddHours(2));
        await _store.AddJobAsync(current);
        await FinishedJob(p, null, T0.AddMinutes(5), "supported");

        var svc = new CiteNalar.Application.Verification.VerificationService(_store);
        var n = await svc.MarkOrphanedJobsAsync("Terputus", startedBefore: T0.AddHours(1));

        Assert.Equal(1, n);
        var jobs = await _store.ListAllJobsAsync();
        var closed = jobs.Single(j => j.Id == old.Id);
        Assert.Equal("failed", closed.Status);
        Assert.Equal("Terputus", closed.Error);
        Assert.NotNull(closed.FinishedAt);
        Assert.Null(jobs.Single(j => j.Id == current.Id).FinishedAt); // job sesi ini tidak disentuh
        Assert.Equal(1, (await _dashboard.GetAsync()).RunningJobs);
    }

    [Fact]
    public async Task Archived_projects_are_not_listed_as_recent()
    {
        var p = new ResearchProject("Lama", T0);
        p.Archive(T0.AddDays(1));
        await _store.AddProjectAsync(p);
        var s = await _dashboard.GetAsync();
        Assert.Equal(0, s.ActiveProjects);
        Assert.Empty(s.RecentProjects);
    }
}

public sealed class CommandSearchTests
{
    private static readonly CommandItem[] Items =
    [
        new("page:search", "Halaman", "Pencarian akademik", "Temukan", "cari publikasi doi"),
        new("page:verify", "Halaman", "Verifikasi sitasi", "Integritas riset", "cek referensi halusinasi"),
        new("action:new-project", "Tindakan", "Proyek baru"),
        new("project:1", "Proyek", "Analisis Sentimen Ulasan"),
    ];

    [Fact]
    public void Empty_query_keeps_original_order()
    {
        Assert.Equal(Items.Select(i => i.Id), CommandSearch.Filter(Items, "").Select(i => i.Id));
    }

    [Fact]
    public void All_tokens_must_match_and_title_prefix_ranks_first()
    {
        Assert.Equal(["page:verify"], CommandSearch.Filter(Items, "ver sitasi").Select(i => i.Id));
        Assert.Equal("page:search", CommandSearch.Filter(Items, "doi").Single().Id); // kata kunci
        Assert.Empty(CommandSearch.Filter(Items, "verifikasi doi"));
        Assert.Equal("action:new-project", CommandSearch.Filter(Items, "pro").First().Id); // awal judul
    }

    [Fact]
    public void Matching_ignores_case_and_diacritics()
    {
        Assert.Equal("project:1", CommandSearch.Filter(Items, "ANÁLISIS").Single().Id);
        Assert.Equal("analisis", CommandSearch.Normalize("Análisis"));
    }
}
