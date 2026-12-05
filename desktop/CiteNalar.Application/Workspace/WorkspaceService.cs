using System.Security.Cryptography;
using CiteNalar.Application.Verification;
using CiteNalar.Domain.Documents;
using CiteNalar.Domain.Projects;

namespace CiteNalar.Application.Workspace;

/// <summary>Proyek & dokumen. Proyek aktif disimpan di memori (dipilih pengguna di header/halaman Proyek).</summary>
public sealed class WorkspaceService(IWorkspaceStore store, IDocumentStorage storage, TimeProvider? clock = null)
{
    public const long MaxDocumentBytes = 50L * 1024 * 1024;
    private static readonly Dictionary<string, string> Formats = new(StringComparer.OrdinalIgnoreCase)
    {
        [".pdf"] = "pdf", [".docx"] = "docx", [".txt"] = "txt", [".md"] = "md", [".markdown"] = "md",
    };

    private readonly TimeProvider _clock = clock ?? TimeProvider.System;

    public Guid? ActiveProjectId { get; private set; }

    public event Action? ActiveProjectChanged;

    public void SetActiveProject(Guid? id)
    {
        ActiveProjectId = id;
        ActiveProjectChanged?.Invoke();
    }

    public Task<IReadOnlyList<ResearchProject>> ListProjectsAsync(CancellationToken ct = default) => store.ListProjectsAsync(ct);

    /// <summary>Bila belum ada proyek aktif (mis. setelah aplikasi dibuka), pilih proyek aktif yang terakhir diubah.</summary>
    public async Task<Guid?> EnsureActiveProjectAsync(CancellationToken ct = default)
    {
        if (ActiveProjectId is null)
        {
            var recent = (await store.ListProjectsAsync(ct).ConfigureAwait(false))
                .FirstOrDefault(p => p.Status == ResearchProjectStatus.Active);
            if (recent is not null)
            {
                SetActiveProject(recent.Id);
            }
        }
        return ActiveProjectId;
    }

    public Task<ResearchProject?> GetProjectAsync(Guid id, CancellationToken ct = default) => store.GetProjectAsync(id, ct);

    public async Task<ResearchProject> CreateProjectAsync(string title, string? description, CancellationToken ct = default)
    {
        var p = new ResearchProject(title, _clock.GetUtcNow(), string.IsNullOrWhiteSpace(description) ? null : description.Trim());
        await store.AddProjectAsync(p, ct).ConfigureAwait(false);
        return p;
    }

    public async Task RenameProjectAsync(Guid id, string title, CancellationToken ct = default)
    {
        var p = await store.GetProjectAsync(id, ct).ConfigureAwait(false) ?? throw new KeyNotFoundException();
        p.Rename(title, _clock.GetUtcNow());
        await store.UpdateProjectAsync(p, ct).ConfigureAwait(false);
    }

    public async Task ArchiveProjectAsync(Guid id, CancellationToken ct = default)
    {
        var p = await store.GetProjectAsync(id, ct).ConfigureAwait(false) ?? throw new KeyNotFoundException();
        p.Archive(_clock.GetUtcNow());
        await store.UpdateProjectAsync(p, ct).ConfigureAwait(false);
        if (ActiveProjectId == id)
        {
            SetActiveProject(null);
        }
    }

    public Task<IReadOnlyList<ProjectDocument>> ListDocumentsAsync(Guid projectId, CancellationToken ct = default) =>
        store.ListDocumentsAsync(projectId, ct);

    public Task<ProjectDocument?> GetDocumentAsync(Guid id, CancellationToken ct = default) => store.GetDocumentAsync(id, ct);

    public static string? FormatOf(string fileName) =>
        Formats.TryGetValue(Path.GetExtension(fileName), out var f) ? f : null;

    /// <summary>Salin dokumen ke folder data engine (nama = sha256) dan catat di app.db. Duplikat per proyek dikembalikan apa adanya.</summary>
    public async Task<(ProjectDocument Document, bool Duplicate)> ImportDocumentAsync(Guid projectId, Stream content, string fileName,
        CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(content);
        var format = FormatOf(fileName) ?? throw new InvalidOperationException("Format didukung: PDF, DOCX, TXT, MD.");
        using var buffer = new MemoryStream();
        await content.CopyToAsync(buffer, ct).ConfigureAwait(false);
        if (buffer.Length > MaxDocumentBytes)
        {
            throw new InvalidOperationException("Dokumen lebih dari 50 MB.");
        }
        if (buffer.Length == 0)
        {
            throw new InvalidOperationException("Dokumen kosong.");
        }
        var sha = Convert.ToHexStringLower(SHA256.HashData(buffer.GetBuffer().AsSpan(0, (int)buffer.Length)));
        var existing = await store.FindDocumentAsync(projectId, sha, ct).ConfigureAwait(false);
        if (existing is not null)
        {
            return (existing, true);
        }
        buffer.Position = 0;
        var stored = await storage.SaveAsync(buffer, sha, Path.GetExtension(fileName).ToLowerInvariant(), ct).ConfigureAwait(false);
        var doc = new ProjectDocument(projectId, Path.GetFileName(fileName), stored, sha, buffer.Length, format, _clock.GetUtcNow());
        await store.AddDocumentAsync(doc, ct).ConfigureAwait(false);
        return (doc, false);
    }

    public async Task<bool> DeleteDocumentAsync(Guid id, CancellationToken ct = default)
    {
        var doc = await store.GetDocumentAsync(id, ct).ConfigureAwait(false);
        if (doc is null)
        {
            return false;
        }
        var removed = await store.DeleteDocumentAsync(id, ct).ConfigureAwait(false);
        // Berkas dinamai sha256 sehingga bisa dipakai proyek lain; hapus hanya bila tak ada yang memakai.
        if (!await AnyOtherReferenceAsync(doc, ct).ConfigureAwait(false))
        {
            storage.Delete(doc.StoredPath);
        }
        return removed;
    }

    private async Task<bool> AnyOtherReferenceAsync(ProjectDocument doc, CancellationToken ct)
    {
        foreach (var p in await store.ListProjectsAsync(ct).ConfigureAwait(false))
        {
            if (await store.FindDocumentAsync(p.Id, doc.Sha256, ct).ConfigureAwait(false) is not null)
            {
                return true;
            }
        }
        return false;
    }
}
