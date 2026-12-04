using CiteNalar.Domain.Projects;
using CiteNalar.Domain.Verification;

namespace CiteNalar.Tests;

public class DomainTests
{
    private static readonly DateTimeOffset Now = new(2026, 12, 5, 0, 0, 0, TimeSpan.Zero);

    [Fact]
    public void Project_title_is_trimmed_and_required()
    {
        var p = new ResearchProject("  Tesis HCV-RAG  ", Now);
        Assert.Equal("Tesis HCV-RAG", p.Title);
        Assert.Throws<ArgumentException>(() => new ResearchProject("   ", Now));
    }

    [Fact]
    public void Archived_project_cannot_be_renamed()
    {
        var p = new ResearchProject("A", Now);
        p.Archive(Now.AddMinutes(1));
        Assert.Equal(ResearchProjectStatus.Archived, p.Status);
        Assert.Throws<InvalidOperationException>(() => p.Rename("B", Now.AddMinutes(2)));
    }

    [Theory]
    [InlineData(VerificationStatus.Unverified, true)]
    [InlineData(VerificationStatus.InsufficientEvidence, true)]
    [InlineData(VerificationStatus.SuspectedFabricated, false)]
    [InlineData(VerificationStatus.Unsupported, false)]
    public void Abstention_statuses_are_neutral(VerificationStatus status, bool expected)
    {
        Assert.Equal(expected, status.IsAbstention());
    }

    [Fact]
    public void Wire_values_match_api_contract()
    {
        var all = Enum.GetValues<VerificationStatus>().Select(s => s.ToWireValue()).ToArray();
        Assert.Equal(8, all.Distinct().Count());
        Assert.Contains("suspected_fabricated", all);
        Assert.Contains("insufficient_evidence", all);
    }
}
