using System.Globalization;
using CiteNalar.Application.Workspace;
using CiteNalar.Domain.Documents;

namespace CiteNalar.Tests;

public sealed class DocumentSummaryTests
{
    private static readonly CultureInfo Id = CultureInfo.GetCultureInfo("id-ID");
    private static readonly DateTimeOffset T0 = new(2026, 12, 3, 9, 0, 0, TimeSpan.Zero);
    private static readonly Guid P = Guid.NewGuid();
    private static readonly string[] Names = ["Naskah_JISI.docx", "Tesis_Bab2.md", "Puspitasari_2020.pdf"];

    private static ProjectDocument Doc(string name = "bab2.docx", long size = 486 * 1024) =>
        new(P, name, "documents/a.docx", new string('a', 64), size, "docx", T0.AddDays(-12));

    private static VerificationJobRecord Job(ProjectDocument d, string state, int done, int total, string counts, DateTimeOffset at)
    {
        var j = new VerificationJobRecord(P, d.Id, "e1", "p1", "M7", "{}", total, at);
        j.Finish(state, done, counts, "{}", at.AddMinutes(10), null);
        return j;
    }

    [Fact]
    public void Unverified_document_says_so_and_has_no_bar()
    {
        var c = DocumentSummary.Build(Doc(), null, T0, Id);
        Assert.False(c.Verified);
        Assert.Equal("Belum pernah diverifikasi", c.LastLine);
        Assert.Equal("belum", c.LastShort);
        Assert.Null(c.Legend);
        Assert.Empty(c.Segments);
        Assert.Equal(("DOCX", "486 KB"), (c.FormatLabel, c.SizeLabel));
        Assert.Equal("Dokumen ini belum pernah diverifikasi, jadi tidak ada riwayat yang terpengaruh.", DocumentSummary.DeleteHistoryText(c, Id));
    }

    [Fact]
    public void Completed_job_summarises_counts_and_review_items()
    {
        var d = Doc();
        var j = Job(d, "completed", 38, 38, """{"supported":22,"unsupported":6,"invalid_metadata":3,"insufficient_evidence":7}""", T0);
        var c = DocumentSummary.Build(d, j, T0.AddDays(4), Id);
        Assert.StartsWith("Selesai 3 Des", c.LastLine, StringComparison.Ordinal);
        Assert.EndsWith("· 38 sitasi", c.LastLine, StringComparison.Ordinal);
        Assert.Equal("Selesai · 38/38 · 3 hari lalu", c.LastShort);
        Assert.Equal("22 didukung · 9 perlu ditinjau", c.Legend);
        Assert.Equal(["supported", "unsupported", "invalid_metadata", "insufficient_evidence"], c.Segments.Select(s => s.Status));
        Assert.Equal(100.0, c.Segments.Sum(s => s.Percent), 6);
        Assert.Equal("Riwayat verifikasinya (3 Des, 38 sitasi) tetap ada di Riwayat verifikasi.", DocumentSummary.DeleteHistoryText(c, Id));
    }

    [Fact]
    public void Cancelled_job_shows_partial_progress_and_a_pending_segment()
    {
        var d = Doc();
        var j = Job(d, "cancelled", 20, 54, """{"supported":14,"unsupported":2,"suspected_fabricated":1,"insufficient_evidence":3}""", T0);
        var c = DocumentSummary.Build(d, j, T0.AddHours(5), Id);
        Assert.Contains("Dibatalkan", c.LastLine, StringComparison.Ordinal);
        Assert.EndsWith("20 dari 54 sitasi", c.LastLine, StringComparison.Ordinal);
        Assert.Equal("Dibatalkan · 20/54 · 4 jam lalu", c.LastShort);
        var pending = c.Segments[^1];
        Assert.Equal(("pending", 34), (pending.Status, pending.Count));
        Assert.Equal(100.0 * 34 / 54, pending.Percent, 6);
    }

    [Fact]
    public void Last_jobs_take_the_newest_per_document_in_the_project_only()
    {
        var a = Doc("a.docx");
        var b = Doc("b.docx");
        var old = Job(a, "completed", 1, 1, "{}", T0);
        var newer = Job(a, "cancelled", 0, 1, "{}", T0.AddDays(1));
        var onB = Job(b, "completed", 1, 1, "{}", T0);
        var otherProject = new VerificationJobRecord(Guid.NewGuid(), a.Id, "x", "p", "M1", "{}", 1, T0.AddDays(2));
        var noDoc = new VerificationJobRecord(P, null, "y", "p", "M1", "{}", 1, T0.AddDays(3));
        var last = DocumentSummary.LastJobs([old, newer, onB, otherProject, noDoc], P);
        Assert.Equal(2, last.Count);
        Assert.Same(newer, last[a.Id]);
        Assert.Same(onB, last[b.Id]);
    }

    [Fact]
    public void Filter_matches_names_case_insensitively()
    {
        var cards = Names
            .Select(n => DocumentSummary.Build(Doc(n), null, T0, Id)).ToList();
        Assert.Equal(["Tesis_Bab2.md"], DocumentSummary.Filter(cards, " bab2 ").Select(c => c.Doc.FileName));
        Assert.Equal(3, DocumentSummary.Filter(cards, "").Count);
    }

    [Theory]
    [InlineData(500L, "1 KB")]
    [InlineData(64L * 1024, "64 KB")]
    [InlineData(1_300_000L, "1,2 MB")]
    public void Size_label(long bytes, string expected) => Assert.Equal(expected, DocumentSummary.Size(bytes, Id));
}
