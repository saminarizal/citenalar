using System.Text.Json;
using CiteNalar.Application.Analytics;
using CiteNalar.Application.Library;
using CiteNalar.Domain.Documents;
using CiteNalar.Domain.Projects;
using CiteNalar.Infrastructure.Persistence;
using CiteNalar.Shared.Engine;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;

namespace CiteNalar.Tests;

public sealed class LibraryTests : IDisposable
{
    private readonly SqliteConnection _connection = new("Data Source=:memory:");
    private readonly SqliteWorkspaceStore _workspace;
    private readonly SqliteLibraryStore _store;
    private readonly LibraryService _library;
    private static readonly DateTimeOffset T0 = new(2026, 12, 1, 8, 0, 0, TimeSpan.Zero);

    public LibraryTests()
    {
        _connection.Open();
        var f = new Factory(_connection);
        _workspace = new SqliteWorkspaceStore(f);
        _store = new SqliteLibraryStore(f);
        _library = new LibraryService(_store, _workspace);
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

    private static PublicationDto Pub(string provider, string? doi, string title, int? year, int? cites, string retrieved = "2026-12-01T00:00:00Z",
        string? venue = "Jurnal Contoh", bool? oa = null, params string[] authors) =>
        new(provider, null, title, authors.Select(a => new AuthorDto(a, null, null, null)).ToList(), year, venue, null, [], "journal-article",
            null, null, new IdentifiersDto(doi, null, null, provider == "openalex" ? "W1" : null, provider == "s2" ? "S1" : null, null, null),
            oa, null, cites is { } c ? new CitationCountDto(provider, c, retrieved) : null, null, retrieved, null);

    private async Task<ResearchProject> Project()
    {
        var p = new ResearchProject("Tesis", T0);
        await _workspace.AddProjectAsync(p);
        return p;
    }

    [Fact]
    public async Task Duplicates_merge_by_doi_and_by_title_year_keeping_counts_per_source()
    {
        var p = await Project();
        var r1 = await _library.AddAsync(p.Id, [LibraryEntry.From(Pub("openalex", "https://doi.org/10.1234/A", "Hybrid Retrieval", 2024, 31, authors: ["Rina Contoh"]))], "search");
        var r2 = await _library.AddAsync(p.Id, [
            LibraryEntry.From(Pub("s2", "10.1234/a", "Hybrid retrieval", 2024, 28)),             // DOI sama (beda huruf)
            LibraryEntry.From(Pub("crossref", null, "Survei: halusinasi LLM", 2023, null)),
            LibraryEntry.From(Pub("import", null, "Survei halusinasi LLM", 2023, null)),           // judul+tahun sama
            LibraryEntry.From(Pub("import", null, " ", 2023, null)),                               // tanpa judul → dilewati
        ], "search");

        Assert.Equal(new AddResult(1, 0, 0), r1);
        Assert.Equal(new AddResult(1, 2, 1), r2);
        var items = await _library.ListAsync(p.Id);
        Assert.Equal(2, items.Count);
        var a = items.Single(i => i.Doi == "10.1234/a");
        Assert.Equal(new[] { "openalex", "s2" }, LibraryService.CitationCounts(a).Select(c => c.Provider)); // tidak dijumlahkan
        Assert.Equal(new[] { "openalex", "s2" }, LibraryService.Sources(a));
        Assert.Equal("Rina Contoh", LibraryService.Authors(a).Single());
        Assert.Equal("W1", LibraryService.Identifiers(a).Openalex);
        Assert.Equal("S1", LibraryService.Identifiers(a).S2);
    }

    [Fact]
    public async Task Organize_and_export_bibtex_ris_csl()
    {
        var p = await Project();
        await _library.AddAsync(p.Id, [
            LibraryEntry.From(Pub("openalex", "10.1234/a", "Hybrid {retrieval} & NLI", 2024, 3, authors: ["Contoh, Rina", "Pratama, Budi"])),
            LibraryEntry.From(Pub("openalex", "10.1234/b", "Hybrid search", 2024, 1, authors: ["Contoh, Rina"])),
        ], "search", collection: "Bab 2");
        var items = await _library.ListAsync(p.Id);
        var first = items.Single(i => i.Doi == "10.1234/a");
        await _library.OrganizeAsync(first, "Bab 3", ["retrieval", " retrieval ", "nli"], "catatan");

        items = await _library.ListAsync(p.Id);
        Assert.Equal("Bab 3", items.Single(i => i.Doi == "10.1234/a").Collection);
        Assert.Equal(["retrieval", "nli"], LibraryService.Tags(items.Single(i => i.Doi == "10.1234/a")));
        Assert.Equal("Bab 2", items.Single(i => i.Doi == "10.1234/b").Collection);

        var keys = LibraryExport.CiteKeys(items.OrderBy(i => i.Doi).ToList());
        Assert.Equal("contoh2024hybrid", keys[items.Single(i => i.Doi == "10.1234/a").Id]);
        Assert.Equal("contoh2024hybrida", keys[items.Single(i => i.Doi == "10.1234/b").Id]);

        var bib = LibraryExport.BibTeX(items.OrderBy(i => i.Doi).ToList());
        Assert.Contains("@article{contoh2024hybrid,", bib, StringComparison.Ordinal);
        Assert.Contains("title = {Hybrid \\{retrieval\\} \\& NLI}", bib, StringComparison.Ordinal);
        Assert.Contains("author = {Contoh, Rina and Pratama, Budi}", bib, StringComparison.Ordinal);
        Assert.Contains("AU  - Pratama, Budi", LibraryExport.Ris(items), StringComparison.Ordinal);
        using var csl = JsonDocument.Parse(LibraryExport.CslJson(items));
        Assert.Equal(2, csl.RootElement.GetArrayLength());
        Assert.StartsWith("Contoh, Rina, & Pratama, Budi (2024). Hybrid {retrieval} & NLI. Jurnal Contoh. https://doi.org/10.1234/a",
            LibraryExport.Apa(items.Single(i => i.Doi == "10.1234/a")), StringComparison.Ordinal);
    }

    [Fact]
    public void Bibliometrics_use_one_citation_source_and_report_missing()
    {
        var items = new List<CiteNalar.Domain.Library.LibraryItem>();
        var p = Guid.NewGuid();
        void Add(string title, int year, string? venue, params (string Prov, int N)[] counts)
        {
            var i = new CiteNalar.Domain.Library.LibraryItem(p, "test", T0);
            i.SetMetadata(null, title, "[\"A\"]", year, venue, null, year > 2020, null, null, "{}",
                JsonSerializer.Serialize(counts.Select(c => new CitationCountDto(c.Prov, c.N, "2026-12-01")).ToList(), LibraryJsonContext.Default.ListCitationCountDto),
                "[\"openalex\"]", "{}", T0);
            items.Add(i);
        }
        Add("A", 2018, "J1", ("openalex", 10), ("s2", 99));
        Add("B", 2020, "J1", ("openalex", 4));
        Add("C", 2022, "J2", ("openalex", 3));
        Add("D", 2024, null, ("s2", 50));

        var b = BibliometricsCalculator.Compute(items, "openalex", 2026);
        Assert.Equal(4, b.Total);
        Assert.Equal(3, b.WithCitationData);       // D tidak punya data OpenAlex
        Assert.Equal(17, b.TotalCitations);         // bukan 10 + 99 + …
        Assert.Equal(3, b.HIndex);
        Assert.Equal(3, BibliometricsCalculator.GIndex([10, 4, 3]));
        Assert.Equal(1, b.I10Index);
        Assert.Equal("J1", b.Venues[0].Key);
        Assert.Equal(2, b.OpenAccess);
        Assert.Equal(2020, b.MedianYear);
        Assert.Equal(1.1, b.MostCited[0].PerYear);  // 10 / (2026-2018+1)
        Assert.Equal(new[] { "openalex", "s2" }, b.CitationProviders);
        Assert.Equal(50, BibliometricsCalculator.Compute(items, "s2", 2026).MostCited[1].Citations);
    }

    [Fact]
    public async Task Usage_links_library_items_to_latest_verification_by_doi()
    {
        var p = await Project();
        await _library.AddAsync(p.Id, [LibraryEntry.From(Pub("openalex", "10.1234/a", "Hybrid retrieval", 2024, 3))], "search");
        var d = new ProjectDocument(p.Id, "bab2.docx", "documents/a.docx", new string('a', 64), 1, "docx", T0);
        await _workspace.AddDocumentAsync(d);
        var job = new VerificationJobRecord(p.Id, d.Id, "e", "0.1", "M1", "{}", 2, T0);
        await _workspace.AddJobAsync(job);
        UnifiedRecordDto matched = new("c1", "Hybrid retrieval", [], 2024, null, null, [], null, null, null, false,
            new IdentifiersDto("10.1234/A", null, null, null, null, null, null), [], null, null, null, [], [], new Dictionary<string, string>(), null, "consistent", [], [], []);
        string Res(string status) => JsonSerializer.Serialize(new ItemResultDto("x", "r", "[1]", "done",
            new CitationResultDto("M1", "k", new MetadataDto("found", "full", "doi", 1, matched, null, [], "none", [], [], [], "t"), [], null, null, null,
                new DecisionDto(status, null, null, false, null, false, [], [], new ThresholdProfileDto("p", true)),
                new ExplanationDto("t", "id", status, "e", []), new Dictionary<string, string>(), new Dictionary<string, int>()), null),
            VerificationJsonContext.Default.ItemResultDto);
        await _workspace.AddResultsAsync([
            new VerificationResultRecord(job.Id, "c1", "[1]", "k", "ref", "supported", null, false, "", Res("supported"), T0),
            new VerificationResultRecord(job.Id, "c2", "[2]", "k", "ref", "invalid_metadata", null, false, "", Res("invalid_metadata"), T0),
        ]);
        job.Finish("completed", 2, "{}", "{}", T0.AddMinutes(1), null);
        await _workspace.UpdateJobAsync(job);

        var items = await _library.ListAsync(p.Id);
        var usage = await _library.UsageAsync(p.Id, items);
        var u = usage[items[0].Id];
        Assert.Equal(2, u.Citations);
        Assert.Equal("invalid_metadata", u.WorstStatus);
        Assert.Equal(["bab2.docx"], u.Documents);
    }
}

public sealed class AuthorGroupingTests
{
    private static AuthorCandidateDto C(string prov, string id, string name, string? orcid, int works) =>
        new(prov, id, name, orcid, [], works, null, null, null, [], [], null, "2026-12-01");

    [Fact]
    public void Groups_only_by_orcid_never_by_name()
    {
        var g = AuthorGrouping.Group([
            C("openalex", "A1", "Rina Contoh", "0000-0002-1825-0097", 42),
            C("s2", "S1", "Rina Contoh", "0000-0002-1825-0097", 39),
            C("openalex", "A2", "Rina Contoh", null, 17),   // nama sama, tanpa ORCID → terpisah
            C("s2", "S2", "R. Contoh", null, 6),
        ]);
        Assert.Equal(3, g.Count);
        Assert.Equal(new[] { "openalex", "s2" }, g[0].Members.Select(m => m.Provider));
        Assert.Equal("openalex:A2", g[1].Key);
    }

    [Fact]
    public void Merge_works_by_doi_keeps_counts_per_source()
    {
        static PublicationDto W(string prov, string? doi, string title, int cites) =>
            new(prov, null, title, [], 2024, null, null, [], null, null, null, new IdentifiersDto(doi, null, null, null, null, null, null),
                null, null, new CitationCountDto(prov, cites, "t"), null, "t", null);
        var m = AuthorGrouping.MergeWorks([W("openalex", "10.1/X", "A", 31), W("s2", "10.1/x", "A", 28), W("s2", null, "B", 50)]);
        Assert.Equal(2, m.Count);
        Assert.Equal("B", m[0].First.Title); // diurutkan menurut jumlah sitasi tertinggi di satu sumber
        Assert.Equal(new[] { 31, 28 }, m[1].Counts.Select(c => c.Count));
    }
}
