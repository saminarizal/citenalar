using CiteNalar.Application.Search;
using CiteNalar.Domain.Search;
using CiteNalar.Infrastructure.Persistence;
using CiteNalar.Shared.Engine;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Tests;

public sealed class SearchHistoryTests : IDisposable
{
    private readonly SqliteConnection _connection = new("Data Source=:memory:");
    private readonly Factory _factory;

    public SearchHistoryTests()
    {
        _connection.Open();
        _factory = new Factory(_connection);
    }

    public void Dispose() => _connection.Dispose();

    private sealed class Factory(SqliteConnection connection) : IDbContextFactory<AppDbContext>
    {
        public AppDbContext CreateDbContext() =>
            new(new DbContextOptionsBuilder<AppDbContext>().UseSqlite(connection).Options);
    }

    private static SearchRequestDto Request(string keywords) => new()
    {
        Query = new SearchQueryDto { Keywords = keywords, YearFrom = 2020, Exclude = ["survey"] },
        Providers = ["crossref", "pubmed"],
        MaxResultsPerProvider = 25,
    };

    private static JobStatusDto Status(string canonical) => new(
        "job1", "completed", new SearchQueryDto { Keywords = "x" }, canonical,
        [
            new ProviderRunDto("crossref", "completed", 25, 1000, false, null, ["w"], null, null, "2026-12-05T01:00:00+00:00", "2026-12-05T01:00:02+00:00", 2000),
            new ProviderRunDto("pubmed", "failed", 0, null, false, null, [], null,
                new ProviderErrorBody("PROVIDER_RATE_LIMITED", "429", "pubmed", "rate_limited", 429, 1.0), null, null, null),
        ],
        true, new DedupStatsDto(25, 24, 1, 0, 0, true), "2026-12-05T01:00:00+00:00", "2026-12-05T01:00:03+00:00");

    [Fact]
    public async Task Migrations_are_idempotent_and_versioned()
    {
        await using var db = _factory.CreateDbContext();
        await AppDatabase.MigrateAsync(db);
        await AppDatabase.MigrateAsync(db);
        Assert.Equal(AppDatabase.LatestVersion, await AppDatabase.CurrentVersionAsync(_connection));
    }

    [Fact]
    public async Task Identical_requests_share_one_entry_and_runs_are_recorded()
    {
        using var store = new SqliteSearchHistoryStore(_factory);
        var service = new SearchHistoryService(store);

        var a = await service.RecordRunAsync(Request("citation hallucination"), Status("citation AND hallucination"), 24);
        var b = await service.RecordRunAsync(Request("citation hallucination"), Status("citation AND hallucination"), 20);
        var c = await service.RecordRunAsync(Request("other"), Status("other"), 3);

        Assert.Equal(a.Id, b.Id);
        Assert.NotEqual(a.Id, c.Id);
        var list = await service.ListAsync();
        Assert.Equal(2, list.Count);
        var saved = list.Single(s => s.Id == a.Id);
        Assert.Equal(2, saved.RunCount);
        Assert.StartsWith("citation AND hallucination", saved.Name, StringComparison.Ordinal);

        var roundtrip = SearchHistoryService.DeserializeRequest(saved);
        Assert.Equal("citation hallucination", roundtrip.Query.Keywords);
        Assert.Equal(new[] { "survey" }, roundtrip.Query.Exclude!.ToArray());
        Assert.Equal(25, roundtrip.MaxResultsPerProvider);

        var runs = await service.ListRunsAsync(a.Id);
        Assert.Equal(2, runs.Count);
        var summary = SearchHistoryService.ParseProviderStatus(runs[0]);
        Assert.Equal("rate_limited", summary.Single(p => p.Provider == "pubmed").ProviderStatus);
        Assert.Contains(runs, r => r.ResultCount == 24);
    }

    [Fact]
    public async Task Rename_and_delete_cascades_runs()
    {
        using var store = new SqliteSearchHistoryStore(_factory);
        var service = new SearchHistoryService(store);
        var saved = await service.RecordRunAsync(Request("x"), Status("x"), 1);

        await service.RenameAsync(saved.Id, "  Tinjauan bab 2  ");
        Assert.Equal("Tinjauan bab 2", (await service.GetAsync(saved.Id))!.Name);
        await Assert.ThrowsAsync<ArgumentException>(() => service.RenameAsync(saved.Id, "   "));

        Assert.True(await service.DeleteAsync(saved.Id));
        Assert.Null(await service.GetAsync(saved.Id));
        Assert.Empty(await service.ListRunsAsync(saved.Id));
        Assert.False(await service.DeleteAsync(saved.Id));
    }

    [Fact]
    public void Default_name_falls_back_to_identifiers()
    {
        var req = new SearchRequestDto { Query = new SearchQueryDto { Doi = "10.1038/nature14539" }, Providers = ["crossref"] };
        Assert.Equal("DOI 10.1038/nature14539", SearchHistoryService.DefaultName(req, null));
    }
}
