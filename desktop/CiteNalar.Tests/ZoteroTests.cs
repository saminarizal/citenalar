using CiteNalar.Application.Engine;
using CiteNalar.Application.Library;
using CiteNalar.Application.Zotero;
using CiteNalar.Domain.Projects;
using CiteNalar.Infrastructure.Persistence;
using CiteNalar.Shared.Engine;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Tests;

public sealed class ZoteroTests : IDisposable
{
    private static readonly DateTimeOffset T0 = new(2026, 12, 6, 8, 0, 0, TimeSpan.Zero);
    private readonly SqliteConnection _connection = new("Data Source=:memory:");
    private readonly SqliteWorkspaceStore _workspace;
    private readonly SqliteLibraryStore _store;
    private readonly LibraryService _library;
    private readonly MemorySecrets _secrets = new();
    private readonly FakeZotero _engine = new();
    private readonly ZoteroService _zotero;

    public ZoteroTests()
    {
        _connection.Open();
        var f = new Factory(_connection);
        _workspace = new SqliteWorkspaceStore(f);
        _store = new SqliteLibraryStore(f);
        _library = new LibraryService(_store, _workspace);
        _zotero = new ZoteroService(_secrets, _engine, _library);
    }

    public void Dispose()
    {
        _store.Dispose();
        _workspace.Dispose();
        _connection.Dispose();
    }

    private sealed class Factory(SqliteConnection c) : IDbContextFactory<AppDbContext>
    {
        public AppDbContext CreateDbContext() => new(new DbContextOptionsBuilder<AppDbContext>().UseSqlite(c).Options);
    }

    private sealed class MemorySecrets : ISecretStore
    {
        public Dictionary<string, string> Items { get; } = new();
        public Task<string?> GetAsync(string key) => Task.FromResult(Items.TryGetValue(key, out var v) ? v : null);
        public Task SetAsync(string key, string value) { Items[key] = value; return Task.CompletedTask; }
        public bool Remove(string key) => Items.Remove(key);
    }

    private sealed class FakeZotero : IZoteroClient
    {
        public bool CanRead { get; set; } = true;
        public List<string> KeysSeen { get; } = [];
        public ZoteroExportRequestDto? LastExport { get; private set; }
        public ZoteroImportRequestDto? LastImport { get; private set; }

        public Task<ZoteroKeyInfoDto> KeyInfoAsync(string apiKey, CancellationToken ct = default)
        {
            KeysSeen.Add(apiKey);
            return Task.FromResult(new ZoteroKeyInfoDto(475425, "penulis", CanRead, true));
        }

        public Task<ZoteroCollectionsDto> CollectionsAsync(string apiKey, CancellationToken ct = default) =>
            Task.FromResult(new ZoteroCollectionsDto(475425, [new ZoteroCollectionDto("COLL0001", "Tesis Bab 2", null, 2)]));

        public Task<ZoteroImportResultDto> ImportAsync(ZoteroImportRequestDto request, CancellationToken ct = default)
        {
            LastImport = request;
            return Task.FromResult(new ZoteroImportResultDto(
            [
                Pub("10.5555/surr.2019", "Surrogate models for coastal morphodynamics", "Jane Santos"),
                Pub(null, "Active learning", "Ana Putri"),
                Pub("10.5555/SURR.2019", "Surrogate models for coastal morphodynamics", "Jane Santos"),
            ], 42, 1));
        }

        public Task<ZoteroExportResultDto> ExportAsync(ZoteroExportRequestDto request, CancellationToken ct = default)
        {
            LastExport = request;
            return Task.FromResult(new ZoteroExportResultDto(request.Items.Count, 0, 0,
                request.Items.Select((_, i) => new ZoteroExportOutcomeDto(i, "created", $"K{i}", null)).ToList()));
        }

        private static PublicationDto Pub(string? doi, string title, string author) =>
            new("zotero", "AAAA1111", title, [new AuthorDto(author, null, null, null)], 2019, "Coastal Engineering", null, [],
                "journalArticle", null, "Abstrak sintetis.", new IdentifiersDto(doi, null, null, null, null, null, null), null, null, null,
                null, "2026-12-06T00:00:00Z", null);
    }

    [Fact]
    public async Task Key_is_checked_before_it_is_stored_and_can_be_removed()
    {
        _engine.CanRead = false;
        await Assert.ThrowsAsync<InvalidOperationException>(() => _zotero.SaveKeyAsync(" abcDEF1234 "));
        Assert.False(await _zotero.HasKeyAsync());

        _engine.CanRead = true;
        var info = await _zotero.SaveKeyAsync(" abcDEF1234 ");
        Assert.Equal("penulis", info.Username);
        Assert.True(await _zotero.HasKeyAsync());
        Assert.Equal("abcDEF1234", _engine.KeysSeen[^1]);

        _zotero.RemoveKey();
        Assert.False(await _zotero.HasKeyAsync());
        await Assert.ThrowsAsync<InvalidOperationException>(() => _zotero.CollectionsAsync());
    }

    [Fact]
    public async Task Import_adds_to_project_library_with_collection_and_merges_duplicates()
    {
        var p = new ResearchProject("Tesis", T0);
        await _workspace.AddProjectAsync(p);
        await _zotero.SaveKeyAsync("abcDEF1234");
        var col = (await _zotero.CollectionsAsync())[0];

        var r = await _zotero.ImportAsync(p.Id, col);

        Assert.Equal("COLL0001", _engine.LastImport!.CollectionKey);
        Assert.Equal(2, r.Added.Added);
        Assert.Equal(1, r.Added.Merged);
        Assert.Equal(1, r.Skipped);
        var items = await _library.ListAsync(p.Id);
        Assert.All(items, i => Assert.Equal("zotero", i.Origin));
        Assert.All(items, i => Assert.Equal("Tesis Bab 2", i.Collection));
    }

    [Fact]
    public async Task Export_sends_library_items_with_doi_url_and_authors()
    {
        var p = new ResearchProject("Tesis", T0);
        await _workspace.AddProjectAsync(p);
        await _zotero.SaveKeyAsync("abcDEF1234");
        await _zotero.ImportAsync(p.Id, null);
        var items = await _library.ListAsync(p.Id);

        var res = await _zotero.ExportAsync(items, null);

        Assert.Equal(items.Count, res.Created);
        var sent = _engine.LastExport!;
        Assert.Null(sent.CollectionKey);
        var surr = sent.Items.Single(i => i.Doi == "10.5555/surr.2019");
        Assert.Equal(["Jane Santos"], surr.Authors);
        Assert.Equal("https://doi.org/10.5555/surr.2019", surr.Url);
        Assert.Equal("Coastal Engineering", surr.Venue);
        Assert.Null(sent.Items.Single(i => i.Doi is null).Url);
        await Assert.ThrowsAsync<InvalidOperationException>(() => _zotero.ExportAsync([], null));
    }
}
