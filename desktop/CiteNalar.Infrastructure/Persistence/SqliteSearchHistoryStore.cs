using CiteNalar.Application.Search;
using CiteNalar.Domain.Search;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Infrastructure.Persistence;

/// <summary>Riwayat pencarian di app.db. Migrasi skema dijalankan sekali sebelum akses pertama.</summary>
public sealed class SqliteSearchHistoryStore(IDbContextFactory<AppDbContext> factory) : ISearchHistoryStore, IDisposable
{
    private readonly SemaphoreSlim _initGate = new(1, 1);
    private bool _initialized;

    private async Task<AppDbContext> OpenAsync(CancellationToken ct)
    {
        var db = await factory.CreateDbContextAsync(ct).ConfigureAwait(false);
        if (!_initialized)
        {
            await _initGate.WaitAsync(ct).ConfigureAwait(false);
            try
            {
                if (!_initialized)
                {
                    await AppDatabase.MigrateAsync(db, ct).ConfigureAwait(false);
                    _initialized = true;
                }
            }
            finally
            {
                _initGate.Release();
            }
        }
        await db.Database.OpenConnectionAsync(ct).ConfigureAwait(false);
        await db.Database.ExecuteSqlRawAsync("PRAGMA foreign_keys = ON;", ct).ConfigureAwait(false);
        return db;
    }

    public async Task<IReadOnlyList<SavedSearch>> ListAsync(CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var all = await db.SavedSearches.AsNoTracking().ToListAsync(ct).ConfigureAwait(false);
        // SQLite tidak dapat ORDER BY DateTimeOffset di SQL; urutkan di memori.
        return all.OrderByDescending(s => s.LastRunAt ?? s.CreatedAt).ToList();
    }

    public async Task<SavedSearch?> GetAsync(Guid id, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        return await db.SavedSearches.AsNoTracking().SingleOrDefaultAsync(s => s.Id == id, ct).ConfigureAwait(false);
    }

    public async Task<SavedSearch?> FindByQueryJsonAsync(string queryJson, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        return await db.SavedSearches.AsNoTracking().FirstOrDefaultAsync(s => s.QueryJson == queryJson, ct)
            .ConfigureAwait(false);
    }

    public async Task AddAsync(SavedSearch search, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.SavedSearches.Add(search);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task UpdateAsync(SavedSearch search, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.SavedSearches.Update(search);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task<bool> DeleteAsync(Guid id, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var n = await db.SavedSearches.Where(s => s.Id == id).ExecuteDeleteAsync(ct).ConfigureAwait(false);
        return n > 0;
    }

    public async Task AddRunAsync(SearchRun run, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.SearchRuns.Add(run);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task<IReadOnlyList<SearchRun>> ListRunsAsync(Guid savedSearchId, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var runs = await db.SearchRuns.AsNoTracking().Where(r => r.SavedSearchId == savedSearchId).ToListAsync(ct)
            .ConfigureAwait(false);
        return runs.OrderByDescending(r => r.StartedAt).ToList();
    }

    public void Dispose() => _initGate.Dispose();
}
