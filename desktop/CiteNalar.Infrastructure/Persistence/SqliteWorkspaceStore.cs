using CiteNalar.Application.Verification;
using CiteNalar.Domain.Documents;
using CiteNalar.Domain.Projects;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Infrastructure.Persistence;

/// <summary>Proyek, dokumen, dan hasil verifikasi di app.db. Migrasi dijalankan sekali sebelum akses pertama.</summary>
public sealed class SqliteWorkspaceStore(IDbContextFactory<AppDbContext> factory) : IWorkspaceStore, IDisposable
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

    public async Task<IReadOnlyList<ResearchProject>> ListProjectsAsync(CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var all = await db.ResearchProjects.AsNoTracking().ToListAsync(ct).ConfigureAwait(false);
        return all.OrderByDescending(p => p.UpdatedAt).ToList();
    }

    public async Task<ResearchProject?> GetProjectAsync(Guid id, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        return await db.ResearchProjects.AsNoTracking().SingleOrDefaultAsync(p => p.Id == id, ct).ConfigureAwait(false);
    }

    public async Task AddProjectAsync(ResearchProject project, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.ResearchProjects.Add(project);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task UpdateProjectAsync(ResearchProject project, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.ResearchProjects.Update(project);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task<IReadOnlyList<ProjectDocument>> ListDocumentsAsync(Guid projectId, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var docs = await db.Documents.AsNoTracking().Where(d => d.ProjectId == projectId).ToListAsync(ct).ConfigureAwait(false);
        return docs.OrderByDescending(d => d.CreatedAt).ToList();
    }

    public async Task<ProjectDocument?> GetDocumentAsync(Guid id, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        return await db.Documents.AsNoTracking().SingleOrDefaultAsync(d => d.Id == id, ct).ConfigureAwait(false);
    }

    public async Task<ProjectDocument?> FindDocumentAsync(Guid projectId, string sha256, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        return await db.Documents.AsNoTracking().FirstOrDefaultAsync(d => d.ProjectId == projectId && d.Sha256 == sha256, ct)
            .ConfigureAwait(false);
    }

    public async Task AddDocumentAsync(ProjectDocument document, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.Documents.Add(document);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task<bool> DeleteDocumentAsync(Guid id, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        return await db.Documents.Where(d => d.Id == id).ExecuteDeleteAsync(ct).ConfigureAwait(false) > 0;
    }

    public async Task AddJobAsync(VerificationJobRecord job, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.VerificationJobs.Add(job);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task UpdateJobAsync(VerificationJobRecord job, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.VerificationJobs.Update(job);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task<IReadOnlyList<VerificationJobRecord>> ListJobsAsync(Guid projectId, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var jobs = await db.VerificationJobs.AsNoTracking().Where(j => j.ProjectId == projectId).ToListAsync(ct).ConfigureAwait(false);
        return jobs.OrderByDescending(j => j.StartedAt).ToList();
    }

    public async Task<VerificationJobRecord?> GetJobAsync(Guid id, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        return await db.VerificationJobs.AsNoTracking().SingleOrDefaultAsync(j => j.Id == id, ct).ConfigureAwait(false);
    }

    public async Task AddResultsAsync(IReadOnlyList<VerificationResultRecord> results, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        db.VerificationResults.AddRange(results);
        await db.SaveChangesAsync(ct).ConfigureAwait(false);
    }

    public async Task<IReadOnlyList<VerificationResultRecord>> ListResultsAsync(Guid jobId, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        return await db.VerificationResults.AsNoTracking().Where(r => r.JobId == jobId).ToListAsync(ct).ConfigureAwait(false);
    }

    public async Task<IReadOnlyDictionary<string, int>> CountResultsByStatusAsync(CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        return await db.VerificationResults.AsNoTracking().GroupBy(r => r.FinalStatus)
            .Select(g => new { g.Key, Count = g.Count() }).ToDictionaryAsync(x => x.Key, x => x.Count, ct).ConfigureAwait(false);
    }

    private static async Task<List<VerificationJobRecord>> LatestFinishedJobsAsync(AppDbContext db, Guid? projectId, CancellationToken ct)
    {
        var q = db.VerificationJobs.AsNoTracking().Where(j => j.FinishedAt != null);
        if (projectId is { } pid) { q = q.Where(j => j.ProjectId == pid); }
        var jobs = await q.ToListAsync(ct).ConfigureAwait(false);
        return jobs.GroupBy(j => (j.ProjectId, Key: j.DocumentId ?? j.Id))
            .Select(g => g.OrderByDescending(j => j.StartedAt).First()).ToList();
    }

    public async Task<IReadOnlyDictionary<string, int>> CountLatestResultsByStatusAsync(CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var latest = (await LatestFinishedJobsAsync(db, null, ct).ConfigureAwait(false)).Select(j => j.Id).ToList();
        if (latest.Count == 0) { return new Dictionary<string, int>(); }
        return await db.VerificationResults.AsNoTracking().Where(r => latest.Contains(r.JobId)).GroupBy(r => r.FinalStatus)
            .Select(g => new { g.Key, Count = g.Count() }).ToDictionaryAsync(x => x.Key, x => x.Count, ct).ConfigureAwait(false);
    }

    public async Task<IReadOnlyList<LatestJobResults>> ListLatestJobResultsAsync(Guid? projectId, CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var jobs = await LatestFinishedJobsAsync(db, projectId, ct).ConfigureAwait(false);
        if (jobs.Count == 0) { return []; }
        var ids = jobs.Select(j => j.Id).ToList();
        var results = (await db.VerificationResults.AsNoTracking().Where(r => ids.Contains(r.JobId)).ToListAsync(ct).ConfigureAwait(false))
            .ToLookup(r => r.JobId);
        return jobs.OrderByDescending(j => j.StartedAt)
            .Select(j => new LatestJobResults(j, results[j.Id].ToList())).ToList();
    }

    public async Task<IReadOnlyList<ProjectDocument>> ListAllDocumentsAsync(CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var docs = await db.Documents.AsNoTracking().ToListAsync(ct).ConfigureAwait(false);
        return docs.OrderByDescending(d => d.CreatedAt).ToList();
    }

    public async Task<IReadOnlyList<VerificationJobRecord>> ListAllJobsAsync(CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var jobs = await db.VerificationJobs.AsNoTracking().ToListAsync(ct).ConfigureAwait(false);
        return jobs.OrderByDescending(j => j.StartedAt).ToList();
    }

    public async Task<(int Projects, int Documents, int Jobs)> CountsAsync(CancellationToken ct = default)
    {
        await using var db = await OpenAsync(ct).ConfigureAwait(false);
        var p = await db.ResearchProjects.CountAsync(x => x.Status == ResearchProjectStatus.Active, ct).ConfigureAwait(false);
        var d = await db.Documents.CountAsync(ct).ConfigureAwait(false);
        var j = await db.VerificationJobs.CountAsync(ct).ConfigureAwait(false);
        return (p, d, j);
    }

    public void Dispose() => _initGate.Dispose();
}
