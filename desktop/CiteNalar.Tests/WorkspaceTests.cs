using System.Text;
using CiteNalar.Application.Verification;
using CiteNalar.Application.Workspace;
using CiteNalar.Infrastructure.Persistence;
using CiteNalar.Shared.Engine;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Tests;

public sealed class WorkspaceTests : IDisposable
{
    private readonly SqliteConnection _connection = new("Data Source=:memory:");
    private readonly string _engineDir = Path.Combine(Path.GetTempPath(), "citenalar-ws-" + Guid.NewGuid().ToString("N"));
    private readonly SqliteWorkspaceStore _store;
    private readonly WorkspaceService _ws;

    public WorkspaceTests()
    {
        _connection.Open();
        _store = new SqliteWorkspaceStore(new Factory(_connection));
        _ws = new WorkspaceService(_store, new FileDocumentStorage(_engineDir));
    }

    public void Dispose()
    {
        _store.Dispose();
        _connection.Dispose();
        if (Directory.Exists(_engineDir)) { Directory.Delete(_engineDir, true); }
    }

    private sealed class Factory(SqliteConnection c) : IDbContextFactory<AppDbContext>
    {
        public AppDbContext CreateDbContext() => new(new DbContextOptionsBuilder<AppDbContext>().UseSqlite(c).Options);
    }

    private static MemoryStream Doc(string text) => new(Encoding.UTF8.GetBytes(text));

    [Fact]
    public async Task Import_dedups_by_hash_and_delete_removes_file()
    {
        var p = await _ws.CreateProjectAsync("Tesis", null);
        var (d1, dup1) = await _ws.ImportDocumentAsync(p.Id, Doc("# A\n\nText [1]."), "paper.md");
        var (d2, dup2) = await _ws.ImportDocumentAsync(p.Id, Doc("# A\n\nText [1]."), "copy.md");
        Assert.False(dup1);
        Assert.True(dup2);
        Assert.Equal(d1.Id, d2.Id);
        Assert.Matches("^documents/[0-9a-f]{64}\\.md$", d1.StoredPath);
        Assert.True(File.Exists(Path.Combine(_engineDir, d1.StoredPath)));
        Assert.Single(await _ws.ListDocumentsAsync(p.Id));

        // file yang sama di proyek lain tidak boleh terhapus saat dihapus dari proyek pertama
        var p2 = await _ws.CreateProjectAsync("Lain", null);
        await _ws.ImportDocumentAsync(p2.Id, Doc("# A\n\nText [1]."), "paper.md");
        Assert.True(await _ws.DeleteDocumentAsync(d1.Id));
        Assert.True(File.Exists(Path.Combine(_engineDir, d1.StoredPath)));
        var other = (await _ws.ListDocumentsAsync(p2.Id)).Single();
        Assert.True(await _ws.DeleteDocumentAsync(other.Id));
        Assert.False(File.Exists(Path.Combine(_engineDir, d1.StoredPath)));
    }

    [Fact]
    public async Task Ensure_active_project_picks_most_recent_active()
    {
        Assert.Null(await _ws.EnsureActiveProjectAsync());
        var old = await _ws.CreateProjectAsync("Lama", null);
        await Task.Delay(5);
        var recent = await _ws.CreateProjectAsync("Baru", null);
        Assert.Equal(recent.Id, await _ws.EnsureActiveProjectAsync());
        await _ws.ArchiveProjectAsync(recent.Id);
        Assert.Null(_ws.ActiveProjectId);
        Assert.Equal(old.Id, await _ws.EnsureActiveProjectAsync());
    }

    [Fact]
    public async Task Import_rejects_unsupported_and_empty()
    {
        var p = await _ws.CreateProjectAsync("Tesis", null);
        await Assert.ThrowsAsync<InvalidOperationException>(() => _ws.ImportDocumentAsync(p.Id, Doc("x"), "a.exe"));
        await Assert.ThrowsAsync<InvalidOperationException>(() => _ws.ImportDocumentAsync(p.Id, Doc(""), "a.pdf"));
    }

    [Fact]
    public async Task Storage_rejects_traversal()
    {
        var s = new FileDocumentStorage(_engineDir);
        Assert.False(s.Delete("../outside.txt"));
        await Assert.ThrowsAsync<ArgumentException>(() => s.SaveAsync(Doc("x"), "../../x", ".md"));
    }

    [Fact]
    public async Task Verification_records_roundtrip_and_counts()
    {
        var p = await _ws.CreateProjectAsync("Tesis", null);
        var (doc, _) = await _ws.ImportDocumentAsync(p.Id, Doc("x [1]."), "p.md");
        var svc = new VerificationService(_store);
        var claim = new VerifyClaimDto("c1", "Claim text", null, "[1]", "r1", new ReferenceInputDto { Title = "Deep learning" });
        var request = new VerifyRequestDto([claim], new PipelineConfigDto { Method = "M1" }, "p.md");
        var running = new VerifyJobStatusDto("job1", "running", "metadata", "hcv-rag@0.1.0", "p.md", "M1", 1, 0, 1, 0,
            new Dictionary<string, int>(), 0, new Dictionary<string, string>(), "2026-12-05T00:00:00+00:00", null, null);
        var job = await svc.RecordStartAsync(p.Id, doc.Id, request, running);
        var done = running with { State = "completed", Phase = "finished", Done = 1, Counts = new Dictionary<string, int> { ["unverified"] = 1 } };
        var item = new ItemResultDto("c1", "r1", "[1]", "error", null, null);
        await svc.RecordFinishAsync(job, done, [item], new Dictionary<string, VerifyClaimDto> { ["c1"] = claim });

        var jobs = await svc.ListJobsAsync(p.Id);
        Assert.Equal("completed", Assert.Single(jobs).Status);
        var res = Assert.Single(await svc.ListResultsAsync(job.Id));
        Assert.Equal("error", res.FinalStatus);
        Assert.Equal("Deep learning", res.ReferenceText);
        Assert.Equal("c1", VerificationService.ParseResult(res)!.CitationId);
        Assert.Equal(1, (await _store.CountResultsByStatusAsync())["error"]);
        Assert.Equal((1, 1, 1), await _store.CountsAsync());
    }
}

public class MappingTests
{
    private static ExtractionDto Extraction() => new(
        "numeric",
        [
            new InTextCitationDto("c1", 0, "[1]", "numeric", [1], null, null, ["r1"], "mapped", []),
            new InTextCitationDto("c2", 1, "[2-3]", "numeric", [2, 3], null, null, ["r2", "r3"], "mapped", []),
            new InTextCitationDto("c3", 2, "(Smith, 2020)", "author_year", [], "smith", "2020", [], "ambiguous", ["r2", "r3"]),
        ],
        [
            new ReferenceEntryDto("r1", 1, "raw1", "10.1/a", null, "2020", "T1", ["A"], null, "high"),
            new ReferenceEntryDto("r2", 2, "raw2", null, null, "2021", "T2", ["B"], null, "high"),
            new ReferenceEntryDto("r3", 3, "raw3", null, null, "2022", "T3", ["C"], null, "low"),
        ],
        [
            new ClaimDto("c1", 0, "Claim one.", "Claim one [1].", "ctx1", null, null, ["r1"]),
            new ClaimDto("c2", 1, "Claim two.", "Claim two [2-3].", "ctx2", null, null, ["r2", "r3"]),
            new ClaimDto("c3", 2, "Claim three.", "Claim three (Smith, 2020).", "ctx3", null, null, []),
        ],
        new Dictionary<string, int>(),
        []);

    [Fact]
    public void Rows_expand_multi_reference_and_leave_ambiguous_unselected()
    {
        var rows = VerificationService.CreateRows(Extraction());
        Assert.Equal(4, rows.Count);
        var amb = rows.Single(r => r.CitationId == "c3");
        Assert.Null(amb.ReferenceId);
        Assert.False(amb.Include);
        Assert.Equal(["r2", "r3"], amb.Candidates);
    }

    [Fact]
    public void Build_claims_uses_user_edits_and_unique_ids()
    {
        var ex = Extraction();
        var rows = VerificationService.CreateRows(ex);
        var amb = rows.Single(r => r.CitationId == "c3");
        amb.ReferenceId = "r3";
        amb.Include = true;
        rows.Single(r => r.CitationId == "c1").Include = false;
        var refs = ex.References.ToDictionary(r => r.Id, r => r.Id == "r3" ? r with { Doi = " 10.9/fixed " } : r);

        var claims = VerificationService.BuildClaims(rows, refs);
        Assert.Equal(["c2:r2", "c2:r3", "c3"], claims.Select(c => c.CitationId).ToArray());
        Assert.Equal("10.9/fixed", claims.Single(c => c.CitationId == "c3").Reference.Doi);
        Assert.Equal("r3", claims.Single(c => c.CitationId == "c3").ReferenceId);
        Assert.Null(claims[0].Reference.Doi);
    }
}
