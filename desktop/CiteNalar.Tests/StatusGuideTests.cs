using CiteNalar.Application.Verification;

namespace CiteNalar.Tests;

public sealed class StatusGuideTests
{
    // Semua status keputusan engine (decision_engine.Status) + status tampilan aplikasi.
    private static readonly string[] EngineStatuses =
    [
        "supported", "unsupported", "contradictory", "invalid_metadata", "irrelevant_citation",
        "suspected_fabricated", "unverified", "insufficient_evidence",
    ];

    [Fact]
    public void Every_status_has_a_complete_plain_explanation()
    {
        foreach (var s in EngineStatuses.Append("error").Append("not_assessed"))
        {
            var info = StatusGuide.Of(s);
            Assert.NotNull(info);
            Assert.False(string.IsNullOrWhiteSpace(info!.Label));
            Assert.EndsWith(".", info.Short, StringComparison.Ordinal);
            Assert.True(info.Meaning.Length > info.Short.Length, s);
            Assert.False(string.IsNullOrWhiteSpace(info.Decided));
            Assert.NotEmpty(info.Actions);
        }
        Assert.Equal(StatusGuide.All.Count, StatusGuide.All.Select(s => s.Status).Distinct().Count());
        Assert.Null(StatusGuide.Of("tidak_ada"));
    }

    [Fact]
    public void Abstaining_statuses_are_marked_as_not_an_accusation()
    {
        Assert.True(StatusGuide.Of("unverified")!.NotAnAccusation);
        Assert.True(StatusGuide.Of("insufficient_evidence")!.NotAnAccusation);
        Assert.Contains("bukan tuduhan", StatusGuide.Of("insufficient_evidence")!.Short, StringComparison.Ordinal);
        Assert.False(StatusGuide.Of("suspected_fabricated")!.NotAnAccusation);
        Assert.Contains("dugaan", StatusGuide.Of("suspected_fabricated")!.Meaning, StringComparison.Ordinal);
        Assert.Equal(StatusGroup.Ok, StatusGuide.Of("supported")!.Group);
    }

    [Fact]
    public void Recommendation_statuses_have_a_meaning_for_candidates_and_metadata_ones_do_not()
    {
        foreach (var s in new[] { "supported", "unsupported", "contradictory", "irrelevant_citation", "insufficient_evidence", "not_assessed" })
        {
            Assert.False(string.IsNullOrWhiteSpace(StatusGuide.Of(s)!.ForSearch), s);
        }
        foreach (var s in new[] { "invalid_metadata", "suspected_fabricated", "unverified", "error" })
        {
            Assert.Null(StatusGuide.Of(s)!.ForSearch);
        }
    }

    [Fact]
    public void Irrelevant_citation_explains_the_threshold_used_by_the_engine()
    {
        var i = StatusGuide.Of("irrelevant_citation")!;
        Assert.Equal("Sitasi tidak relevan", i.Label);
        Assert.Contains("0,25", i.Decided, StringComparison.Ordinal); // decision_engine tau_irrelevant = 0.25
        Assert.Contains("0,50", StatusGuide.Of("supported")!.Decided, StringComparison.Ordinal); // tau_entail = 0.50
    }
}
