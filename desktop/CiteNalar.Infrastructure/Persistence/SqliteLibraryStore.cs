using CiteNalar.Application.Library;
using CiteNalar.Domain.Library;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Infrastructure.Persistence;

/// <summary>Pustaka referensi di app.db (tabel library_items, migrasi v4).</summary>
public sealed class SqliteLibraryStore(IDbContextFactory<AppDbContext> factory) : ILibraryStore, IDisposable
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

    public async Task<IReadOnlyList<LibraryItem>> ListAsync(Guid projectId, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var items = await db.LibraryItems.AsNoTracking().Where(i => i.ProjectId == projectId).ToListAsync(ct).ConfigureAwait(false);
        return items.OrderByDescending(i => i.AddedAt).ToList();
    }

    public async Task AddAsync(LibraryItem item, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.LibraryItems.Add(item);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task UpdateAsync(LibraryItem item, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.LibraryItems.Update(item);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task DeleteAsync(Guid id, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        await db.LibraryItems.Where(i => i.Id == id).ExecuteDeleteAsync(ct).ConfigureAwait(false);
    }

    public void Dispose() => _initGate.Dispose();
}
