using System.IO.Compression;
using System.Text;
using System.Text.Json;
using CiteNalar.Application.Analytics;
using CiteNalar.Application.Reports;
using CiteNalar.Domain.Documents;
using CiteNalar.Domain.Projects;
using CiteNalar.Infrastructure.Persistence;
using CiteNalar.Shared.Engine;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Tests;

public sealed class AnalyticsTests : IDisposable
{
    private readonly SqliteConnection _connection = new("Data Source=:memory:");
    private readonly SqliteWorkspaceStore _store;
    private static readonly DateTimeOffset T0 = new(2026, 12, 1, 8, 0, 0, TimeSpan.Zero);

    public AnalyticsTests()
    {
        _connection.Open();
        _store = new SqliteWorkspaceStore(new Factory(_connection));
    }

    public void Dispose()
    {
        _store.Dispose();
        _connection.Dispose();
    }

    private sealed class Factory(SqliteConnection c) : IDbContextFactory<AppDbContext>
    {
        public AppDbContext CreateDbContext() => new(new DbContextOptionsBuilder<AppDbContext>().UseSqlite(c).Options);
    }

    private static string Item(string id, string status, string claim, string[] evidence, (string Field, string Status)[]? fields = null,
        string[]? indicators = null, (string Provider, string Outcome)[]? attempts = null)
    {
        var meta = new MetadataDto("found", "full", "doi", 1.0, null, null,
            (fields ?? []).Select(f => new FieldCheckDto(f.Field, null, null, null, f.Status)).ToList(), "none",
            (indicators ?? []).Select(c => new IndicatorDto(c, c)).ToList(),
            (attempts ?? []).Select(a => new ProviderAttemptDto(a.Provider, "doi", a.Outcome, null, null, null)).ToList(), [], "2026-12-01");
        var ev = evidence.Select((t, i) => new RetrievedEvidenceDto(
            new EvidenceChunkDto($"c{i}", t, "abstract", null, null, null, null, "openalex", null, null), i + 1, 1.0, i + 1, 0.5, i + 1, 0.03)).ToList();
        var nli = evidence.Length == 0 ? null : new NliDto(0.8, 0.1, 0.1, 0, 0, evidence.Select((_, i) => new NliScoresDto(0.8 - (0.1 * i), 0.1, 0.1)).ToList());
        var res = new CitationResultDto("M7", claim, meta, ev, null, nli, null,
            new DecisionDto(status, null, null, true, 0.4, false, ["R1"], [], new ThresholdProfileDto("default-v0", true)),
            new ExplanationDto("template", "id", status, $"penjelasan {status}", []),
            new Dictionary<string, string> { ["nli"] = "deberta@abc" }, new Dictionary<string, int>());
        return JsonSerializer.Serialize(new ItemResultDto(id, "r" + id, $"[{id}]", "done", res, null), VerificationJsonContext.Default.ItemResultDto);
    }

    private async Task<VerificationJobRecord> Job(ResearchProject p, ProjectDocument d, DateTimeOffset at, params (string Status, string Json, string Ref)[] items)
    {
        var job = new VerificationJobRecord(p.Id, d.Id, Guid.NewGuid().ToString("N"), "0.1", "M7", "{}", items.Length, at);
        await _store.AddJobAsync(job);
        await _store.AddResultsAsync(items.Select((x, i) =>
            new VerificationResultRecord(job.Id, $"c{i}", $"[{i}]", $"klaim {i}", x.Ref, x.Status, 0.4, false, "e", x.Json, at)).ToList());
        var counts = items.GroupBy(x => x.Status).ToDictionary(g => g.Key, g => g.Count());
        job.Finish("completed", items.Length, JsonSerializer.Serialize(counts, VerificationJsonContext.Default.DictionaryStringInt32),
            "{\"nli\":\"deberta@abc\"}", at.AddMinutes(1), null);
        await _store.UpdateJobAsync(job);
        return job;
    }

    private async Task<(ResearchProject, ProjectDocument)> Seed()
    {
        var p = new ResearchProject("Tesis", T0);
        await _store.AddProjectAsync(p);
        var d = new ProjectDocument(p.Id, "bab2.docx", "documents/a.docx", new string('a', 64), 10, "docx", T0);
        await _store.AddDocumentAsync(d);
        // job lama: digantikan job berikutnya untuk dokumen yang sama
        await Job(p, d, T0.AddHours(1),
            ("invalid_metadata", Item("1", "invalid_metadata", "klaim A", [], [("year", "mismatch")]), "Ref A"),
            ("supported", Item("2", "supported", "klaim B", ["bukti B"]), "Ref B"));
        await Job(p, d, T0.AddHours(2),
            ("supported", Item("1", "supported", "Retrieval hibrida meningkatkan recall", ["Hybrid retrieval improves recall of passages.", "Other text."],
                [("year", "match")], null, [("crossref", "found"), ("openalex", "found")]), "Ref A"),
            ("contradictory", Item("2", "contradictory", "klaim B", ["bukti B"], [("title", "minor")], null, [("crossref", "not_found")]), "Ref B"),
            ("contradictory", Item("3", "contradictory", "klaim C", [], [], ["I2"]), "ref b"),
            ("unverified", Item("4", "unverified", "klaim D", []), "Ref D"));
        return (p, d);
    }

    [Fact]
    public async Task Evidence_index_flattens_latest_results_with_nli_per_chunk()
    {
        var (p, d) = await Seed();
        var latest = await _store.ListLatestJobResultsAsync(p.Id);
        var rows = EvidenceIndex.Build(latest, new Dictionary<Guid, string> { [d.Id] = d.FileName });

        Assert.Equal(3, rows.Count); // 2 + 1 potongan dari job terakhir; job lama diabaikan
        var first = rows.Single(r => r.Text.StartsWith("Hybrid", StringComparison.Ordinal));
        Assert.Equal("bab2.docx", first.DocumentName);
        Assert.Equal("supported", first.FinalStatus);
        Assert.Equal(0.8, first.Nli!.Entail, 3);
        Assert.Equal(0.7, rows.Single(r => r.Text == "Other text.").Nli!.Entail, 3);
    }

    [Fact]
    public void Highlighter_marks_shared_terms_by_prefix_and_ignores_short_words()
    {
        var seg = TermHighlighter.Segments("Hybrid retrieval improves recall of passages.", "retrieval hibrida meningkatkan passage dan recall");
        Assert.Equal(["retrieval", "recall", "passages"], seg.Where(s => s.Hit).Select(s => s.Text));
        Assert.Equal("Hybrid retrieval improves recall of passages.", string.Concat(seg.Select(s => s.Text)));
    }

    [Fact]
    public async Task Citation_analytics_counts_issues_problem_references_coverage_and_reruns()
    {
        var (p, _) = await Seed();
        var a = await new CitationAnalyticsService(_store).GetAsync(p.Id);

        Assert.Equal(4, a.Citations);
        Assert.Equal(1, a.Supported);
        Assert.Equal(2, a.NeedsReview);
        Assert.Equal(1, a.Abstained);
        Assert.Equal(["I2", "title"], a.Issues.Select(i => i.Key)); // "year match" bukan masalah
        var prob = Assert.Single(a.ProblemReferences); // "Ref B" dan "ref b" = referensi yang sama
        Assert.Equal(2, prob.Citations);
        Assert.Equal("contradictory", prob.Status);
        var cr = a.Coverage.Single(c => c.Provider == "crossref");
        Assert.Equal((1, 1), (cr.Found, cr.NotFound));
        var rerun = Assert.Single(a.Reruns);
        Assert.Equal(1, rerun.BeforeCounts["invalid_metadata"]);
        Assert.Equal(2, rerun.AfterCounts["contradictory"]);
    }

    [Fact]
    public async Task Project_report_renders_html_csv_and_valid_docx_from_stored_results()
    {
        var (p, _) = await Seed();
        var latest = await _store.ListLatestJobResultsAsync(p.Id);
        var model = await new ProjectReportService(_store).BuildAsync(
            new ReportOptions(p.Id, latest.Select(l => l.Job.Id).ToList(), Details: true, ProviderLog: true));

        Assert.Equal(4, model.Total);
        Assert.Equal("deberta@abc", model.Models["nli"]);
        Assert.Contains("default-v0 (sementara)", model.ThresholdProfiles);

        var html = HtmlReportRenderer.Render(model);
        Assert.Contains("Dari 4 sitasi di 1 dokumen, 1 didukung", html, StringComparison.Ordinal);
        Assert.Contains("Sitasi yang perlu ditinjau (2)", html, StringComparison.Ordinal);

        var csv = Encoding.UTF8.GetString(CsvReportRenderer.Render(model));
        Assert.Equal(5, csv.Split("\r\n", StringSplitOptions.RemoveEmptyEntries).Length);

        using var zip = new ZipArchive(new MemoryStream(DocxReportRenderer.Render(model)));
        var doc = new StreamReader(zip.GetEntry("word/document.xml")!.Open()).ReadToEnd();
        Assert.Contains("Laporan verifikasi sitasi — Tesis", doc, StringComparison.Ordinal);
        Assert.NotNull(zip.GetEntry("[Content_Types].xml"));
        _ = System.Xml.Linq.XDocument.Parse(doc); // XML valid
    }
}
